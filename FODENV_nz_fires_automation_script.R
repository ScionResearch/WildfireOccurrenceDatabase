################################################################################
# CONTACT
################################################################################

# Original code written by Eric (ehslee96@gmail.com)

# updated by L Kiely. Please contact at Laura.Kiely@scionresearch.com

################################################################################
# REQUIRED LIBRARIES
################################################################################

library(rgdal)
library(dplyr)
library(tidyverse)
library(raster)
library(sf)
library(proj4)
library(mapproj)
library(rasterVis)
library(lattice)
library(mapview)

library(terra)
library(readxl)
################################################################################
# PLEASE LOAD POINT AND POLYGON DATA IN THIS STEP
################################################################################

## Make sure fenz points and polygon data are in New Zealand Transverse Mercator
## projection. e.g {(1743575,	5922720), (1743225	5919766), (1644740	6127758)}


startID <- 1
FOD_cur <- data.frame()



## Load point and polygon data here - see python script to prepare input files from different sources ##
points <- read.csv("FOD_input_records_[DATE]_FENZDOCscion.csv")

polygons <- st_read("FOD_input_records_[DATE]", 'FENZDOC_input_polygons') 


### Check if any fires are already in FOD ###
new_IDs = setdiff(points$CADNumber, FOD_cur$OrgID)
points <- points[points$CADNumber %in% new_IDs,]


################################################################################
# MERGING POINTS AND POLYGON DATA & REMOVING SQUARES
################################################################################

# Finding all square polygons: polygons with 4 corners and sqrt(area)==perimeter/4
find_square_polygon <- function(polygon_data){
  polygon_df <- polygon_data
  polygon_df$SHAPE_Area <- st_area(polygon_df)
  polygon_df$SHAPE_Perimeter <- st_length(st_cast(polygon_df,"MULTILINESTRING"))
  polygon_df$num_vertices <- unlist(lapply(1:nrow(polygon_df), \(i) nrow(st_coordinates(polygon_df[i,])) )) 
  square_polygons_ID <- polygon_df[((polygon_df$num_vertices==5) & (round(sqrt(polygon_df$SHAPE_Area)) == round(polygon_df$SHAPE_Perimeter/4.))),]$polyID
  return(square_polygons_ID)
}

#remove square polygons from polygon data
remove_square_polygon <- function(polygon_data, square_polygons_ID){
  polygon_df <- polygon_data
  polygon_df <- polygon_df[!(polygon_df$polyID %in% square_polygons_ID),] 
  return(polygon_df)
}

#remove square polygons IDs from points data
remove_square_polygon_points <- function(point_data, square_polygons_ID){
  point_df <- point_data
  point_df[point_df$polyID %in% square_polygons_ID,'polyID'] = ''
  return(point_df)
}

combine_points_polygons <- function(point_data, polygon_data){
  points_enriched <- merge(point_data, polygon_data, by="polyID", all.x=T)
  return(points_enriched)
}

################################################################################
# POPULATING RELEVANT FIELDS FOR FENZ DATA
################################################################################

# Selecting the relevant columns of FENZ data based on MetaDataDocument
populate_data <- function(data){
  populated <- data.frame(ID = paste0('WOD', as.character(seq(startID, startID+dim(data)[1]-1, 1))),
                          Source = data$Source,
                          OrgID = data$CADNumber,
                          X = data$XCoord,
                          Y = data$YCoord,
                          Lat = rep("NULL", dim(data)[1]),
                          Lon = rep("NULL", dim(data)[1]),
                          MapConfid = data$MapConfid,
                          Day = data$Day,
                          Month = data$Month,
                          Year = data$Year,
                          Time = rep("NULL", dim(data)[1]),
                          Hour = data$Hour,
                          Minute = data$Minute,
                          Season = ifelse(data$Month >= 9 & data$Month <= 11, "Spring",
                                         ifelse(data$Month >= 3 & data$Month <= 5, "Autumn",
                                                ifelse(data$Month >= 6 & data$Month <= 8, "Winter", "Summer"))),
                          StartFY = ifelse(data$Month < 7, data$Year - 1, data$Year),
                          EndFY = ifelse(data$Month > 6, data$Year + 1, data$Year),
                          FY = data$fy,
                          AreaHa = data$VegBurnAreaha,
                          AreaCat = rep("NULL", dim(data)[1]),
                          OrgVeg = data$fbVegDesc, 
                          IgnSource = data$HeatSource,
                          FENZRegion = data$FENZDistrictName,
                          polygon_index = data$polyID,
                          CADoverlap = data$CADoverlap)
  populated$FY = paste(populated$StartFY, "/", populated$EndFY, sep = "")
  populated$Hour = sprintf("%02d",populated$Hour)
  populated$Minute = sprintf("%02d",populated$Minute)
  populated$Time = paste(populated$Hour, populated$Minute, sep = ":")
  populated[populated$polygon_index=='','polygon_index'] = NA
  populated$polygon_index = str_remove(populated$polygon_index,"\\.0")   ###remove .0 on the end of some IDs 
  return(populated)
}

# Creating hectare category
create_hectare_category <- function(data){
  data$AreaCat = ifelse(data$AreaHa < 1, "< 1",
                      ifelse(data$AreaHa >= 1 & data$AreaHa < 5, "1 to 5",
                             ifelse(data$AreaHa >= 5 & data$AreaHa < 10, "5 to 10",
                                    ifelse(data$AreaHa >= 10 & data$AreaHa < 50, "10 to 50",
                                           ifelse(data$AreaHa >= 50 & data$AreaHa < 100, "50 to 100", "> 100")))))
  return(data)
}

# Changing points from NZ Transverse Mercator Projection to WGS84
change_point_projection <- function(data){
  my_data <- data
  proj4string <- "+proj=tmerc +lat_0=0.0 +lon_0=173.0 +k=0.9996 +x_0=1600000.0 +y_0=10000000.0 +datum=WGS84 +units=m "
  new_projection <- proj4::project(c(my_data[, c("X", "Y")]), proj=proj4string, inverse=T)
  my_data$Lon <- new_projection$x
  my_data$Lat <- new_projection$y
  return(my_data)
}


###Checking for fires which have the same X and Y coordinatesand date but different CADNumber.
###It assigns the CAD numbers to CADoverlap. 
### Only need to check for duplicates within the same data as this should be a 
### different date to data already in the FOD. If adding historic data then need to check
### with what is already in the FOD. 
flag_duplicates <- function(data){
  duplicates <- data[duplicated(data[c('X','Y','Year','Month','Day')]),]
  for (index in 1:nrow(duplicates)){
    row = duplicates[index,]
    dups = data[(data$X == row$X)&(data$Y == row$Y)&(data$Year == row$Year)&(data$Month == row$Month)&(data$Day == row$Day),]
    data[data$ID %in% dups$ID,'CADoverlap'] = paste(dups$OrgID, collapse="", seperate = ",")
  }
  return(data)
}




# This is the function to combine the data wrangling function. It will output a 
# clean dataset which we can add elevation, slope, aspect etc.
populate_func <- function(combined_data){
  combined_data <- populate_data(combined_data)
  combined_data <- create_hectare_category(combined_data)
  combined_data <- change_point_projection(combined_data)
  combined_data <- flag_duplicates(combined_data)
  return(combined_data)
}



################################################################################
# FUNCTIONS FOR ADDING ELEVATION
################################################################################

# This function gets the range of longitude and latitudes for a given .tif file
# and puts it inside a dataframe for easy access.
get_long_lat_range <- function(raster_list){
  empty <- data.frame(index = seq(1, length(raster_list), by=1),
                      longitude_min = rep(0, length(raster_list)),
                      longitude_max = rep(0, length(raster_list)),
                      latitude_min = rep(0, length(raster_list)),
                      latitude_max = rep(0, length(raster_list)))
  print('')
  for (index in 1:length(raster_list)){ # length(raster_list)
    raster <- raster_list[[index]]
    x_min <- extent(raster)[1] ; x_max <- extent(raster)[2]
    y_min <- extent(raster)[3] ; y_max <- extent(raster)[4]
    empty$longitude_min[index] <- x_min ; empty$longitude_max[index] <- x_max
    empty$latitude_min[index] <- y_min ; empty$latitude_max[index] <- y_max
  }
  return(empty)
}


# This function adds the point elevations to the data
add_point_elevation <- function(data){
  all_rasters <- get_tiff_files_dem25()
  points_data <- data[is.na(data$polygon_index), ]
  points_data$Elev <- rep(-9999, dim(points_data)[1])
  points_data$MinElev <- rep(-9999, dim(points_data)[1])
  points_data$MaxElev <- rep(-9999, dim(points_data)[1])
  long_lat_range <- get_long_lat_range(all_rasters)
  long_lat <- data.frame(long = points_data$Lon, lat = points_data$Lat) 
  spatial_points <- st_as_sf(x = long_lat, coords = c("long", "lat"),crs = "+proj=longlat +datum=WGS84 +no_defs")
  spatial_points <- as(spatial_points, "Spatial")  
  for (rast in 1:dim(long_lat_range)[1]){  ###loop through raster files and get elevation for all fire points overlapping with that raster file###
    in_rast_range <- (long_lat$long >= long_lat_range$longitude_min[rast]
                        & long_lat$long <= long_lat_range$longitude_max[rast]
                        & long_lat$lat >= long_lat_range$latitude_min[rast]
                        & long_lat$lat <= long_lat_range$latitude_max[rast])
    current_raster <- all_rasters[[rast]]
    extracted_elevation <- terra::extract(rast(current_raster), vect(spatial_points))
    points_data$Elev[in_rast_range] <- extracted_elevation[in_rast_range,2]
  }
  return(points_data)
}

# This function adds the polygon elevation to the data
add_polygon_elevation <- function(data){
  all_rasters <- get_tiff_files_dem25()
  polygon_data <- data[!is.na(data$polygon_index), ]
  polygon_geometries <- merge(polygon_data,polygons, by.x='polygon_index', by.y='polyID')
  polygons_projected <- st_transform(st_as_sf(polygon_geometries), crs( "+proj=longlat +datum=WGS84 +no_defs"))
  
  polygon_data$Elev <- rep(-9999, dim(polygon_data)[1])
  polygon_data$MinElev <- rep(-9999, dim(polygon_data)[1])
  polygon_data$MaxElev <- rep(-9999, dim(polygon_data)[1]) 
  long_lat_range <- get_long_lat_range(all_rasters)
  long_lat <- data.frame(long = polygon_data$Lon,lat = polygon_data$Lat) 
  for (rast in 1:dim(long_lat_range)[1]){  ###loop through raster files and get elevation for all fire polygons overlapping with that raster file###
    in_rast_range <- (long_lat$long >= long_lat_range$longitude_min[rast]
                      & long_lat$long <= long_lat_range$longitude_max[rast]
                      & long_lat$lat >= long_lat_range$latitude_min[rast]
                      & long_lat$lat <= long_lat_range$latitude_max[rast])
    if (sum(in_rast_range)>0){
      current_raster <- all_rasters[[rast]]
      extracted_data <- terra::extract(rast(current_raster), vect(polygons_projected[in_rast_range,]))
      polygon_data$Elev[in_rast_range] <- aggregate(extracted_data[,2], list(extracted_data$ID), FUN=mean)$x
      polygon_data$MinElev[in_rast_range] <- aggregate(extracted_data[,2], list(extracted_data$ID), FUN=min)$x
      polygon_data$MaxElev[in_rast_range] <- aggregate(extracted_data[,2], list(extracted_data$ID), FUN=max)$x      
    } 
  }
  return(polygon_data)
}

# This function combines the outputs from add_point_elevation() and 
# add_polygon_elevation()
combine_elevation_func <- function(data){
  point_elevation <- add_point_elevation(data)
  polygon_elevation <- add_polygon_elevation(data)
  combined_data <- rbind(point_elevation, polygon_elevation)
  return(combined_data)
}

################################################################################
# FUNCTIONS FOR ADDING SLOPE
################################################################################

# This function add the slope to points data
add_points_slope <- function(data){
  points_data <- data[is.na(data$polygon_index), ]
  points_data$Slope <- rep(-9999, dim(points_data)[1])
  points_data$MinSlope <- rep(-9999, dim(points_data)[1])
  points_data$MaxSlope <- rep(-9999, dim(points_data)[1])
  spatial_points <- st_as_sf(x = points_data, coords = c("Lon", "Lat"),
                             crs = "+proj=longlat +datum=WGS84 +no_defs")
  #extracted_slope <- extract(lenz_slope[[1]], spatial_points, buffer = 10, fun = mean, sp = TRUE)
  extracted_slope <- terra::extract(rast(lenz_slope[[1]]), vect(spatial_points), buffer = 10, fun = mean, sp = TRUE)
  points_data$Slope <- as.numeric(levels(extracted_slope$SLOPE)[extracted_slope$SLOPE])    ###SLOPE variable can change name...???  ##need to get character from factor class
  return(points_data)
}

# This function adds the slope to the polygon data
add_polygon_slope <- function(data){
  polygon_data <- data[!is.na(data$polygon_index), ]
  polygon_geometries <- merge(polygon_data,polygons, by.x='polygon_index', by.y='polyID')
  polygons_projected <- st_transform(st_as_sf(polygon_geometries), crs( "+proj=longlat +datum=WGS84 +no_defs"))
  
  polygon_data$Slope <- rep(-9999, dim(polygon_data)[1])
  polygon_data$MinSlope <- rep(-9999, dim(polygon_data)[1])
  polygon_data$MaxSlope <- rep(-9999, dim(polygon_data)[1])
  extracted_data <- terra::extract(rast(lenz_slope[[1]]), vect(polygons_projected))
  extracted_data[,2] <- as.numeric(as.character(extracted_data[,2]))
  
  polygon_data$Slope <- aggregate(extracted_data[,2], list(extracted_data$ID), FUN=mean, na.action=NULL)$x   #may be an issue if nan values. if so check erics code
  polygon_data$MinSlope <- aggregate(extracted_data[,2], list(extracted_data$ID), FUN=min)$x
  polygon_data$MaxSlope <- aggregate(extracted_data[,2], list(extracted_data$ID), FUN=max)$x

  return(polygon_data)
}

# This function combines the outputs from add_points_slope() and add_polygon_slope()
combine_slope_func <- function(data){
  point_slope <- add_points_slope(data)
  polygon_slope <- add_polygon_slope(data)
  combined_data <- rbind(point_slope, polygon_slope)
  return(combined_data)
}

################################################################################
# FUNCTIONS FOR ADDING ASPECT
################################################################################

# This function classifies the slope
slope_classification <- function(aspect){
  if (aspect >= 0 & aspect <= 22.5){
    return("North")
  } else if (aspect > 22.5 & aspect <= 67.5){
    return("Northeast")
  } else if (aspect > 67.5 & aspect <= 112.5){
    return("East")
  } else if (aspect > 112.5 & aspect <= 157.5){
    return("Southeast")
  } else if (aspect > 157.5 & aspect <= 202.5){
    return("South")
  } else if (aspect > 202.5 & aspect <= 247.5){
    return("Southwest")
  } else if (aspect > 247.5 & aspect <= 292.5){
    return("West")
  } else if (aspect > 292.5 & aspect <= 337.5){
    return("Northwest")
  } else if (aspect > 337.5 & aspect <= 360){
    return("North")
  }
}

# This function adds the point aspect to the dataset
add_points_aspect <- function(data){
  points_data <- data[is.na(data$polygon_index), ]
  points_data$AspectDeg <- rep(-9999, dim(points_data)[1])
  points_data$AspectCar <- rep(-9999, dim(points_data)[1])
  points_data$AspectCar2 <- rep(-9999, dim(points_data)[1])
  points_data$AspectCar3 <- rep(-9999, dim(points_data)[1])
  spatial_points <- st_as_sf(x = points_data, coords = c("Lon", "Lat"),
                             crs = "+proj=longlat +datum=WGS84 +no_defs")  
  spatial_points <- as(spatial_points, "Spatial")
  extracted_aspect <- terra::extract(rast(reprojected_aspect_layer), vect(spatial_points))
  points_data$AspectDeg <- extracted_aspect[,2]
  points_data$AspectCar[points_data$AspectDeg >= 0 & points_data$AspectDeg <= 22.5 ] <- "North"
  points_data$AspectCar[points_data$AspectDeg > 22.5 & points_data$AspectDeg <= 67.5 ] <- "Northeast"
  points_data$AspectCar[points_data$AspectDeg > 67.5 & points_data$AspectDeg <= 112.5 ] <- "East"
  points_data$AspectCar[points_data$AspectDeg > 112.5 & points_data$AspectDeg <= 157.5 ] <- "Southeast"
  points_data$AspectCar[points_data$AspectDeg > 157.5 & points_data$AspectDeg <= 202.5 ] <- "South"
  points_data$AspectCar[points_data$AspectDeg > 202.5 & points_data$AspectDeg <= 247.5 ] <- "Southwest"
  points_data$AspectCar[points_data$AspectDeg > 247.5 & points_data$AspectDeg <= 292.5 ] <- "West"
  points_data$AspectCar[points_data$AspectDeg > 292.5 & points_data$AspectDeg <= 337.5 ] <- "Northwest"
  points_data$AspectCar[points_data$AspectDeg > 337.5 & points_data$AspectDeg <= 360 ] <- "North"
  
  return(points_data)
}

# This function adds the polygon aspect to the dataset
add_polygon_aspect <- function(data){
  polygon_data <- data[!is.na(data$polygon_index), ]
  polygon_geometries <- merge(polygon_data,polygons, by.x='polygon_index', by.y='polyID')
  polygons_projected <- st_transform(st_as_sf(polygon_geometries), crs( "+proj=longlat +datum=WGS84 +no_defs"))
  
  polygon_data$AspectDeg <- rep(-9999, dim(polygon_data)[1])
  polygon_data$AspectCar <- rep(-9999, dim(polygon_data)[1])
  polygon_data$AspectCar2 <- rep(-9999, dim(polygon_data)[1])
  polygon_data$AspectCar3 <- rep(-9999, dim(polygon_data)[1])
  spatial_points <- st_as_sf(x = polygon_data, coords = c("Lon", "Lat"),
                             crs = "+proj=longlat +datum=WGS84 +no_defs")  
  spatial_points <- as(spatial_points, "Spatial")
  extracted_aspect <- terra::extract(reprojected_aspect_layer, spatial_points)
  polygon_data$AspectDeg <- extracted_aspect
  for (index in 1:dim(polygon_data)[1]){
    extracted_values <- terra::extract(rast(reprojected_aspect_layer), vect(polygons_projected[index,]))[,2]
    direction_list <- c()
    for (index2 in 1:length(extracted_values)){
      aspect <- extracted_values[index2]
      direction_list[[index2]] <- slope_classification(aspect)
    }
    direction_list <- do.call(rbind, direction_list)
    direction_list <- as.data.frame(table(direction_list))
    direction_list <- direction_list[order(direction_list$Freq, decreasing=T), ]
    if (is.na(direction_list$direction_list[1]) == F){
      polygon_data$AspectCar[index] <- as.character(direction_list$direction_list[1])
    }
    if (is.na(direction_list$direction_list[2]) == F){
      polygon_data$AspectCar2[index] <- as.character(direction_list$direction_list[2])
    }
    if (is.na(direction_list$direction_list[3]) == F){
      polygon_data$AspectCar3[index] <- as.character(direction_list$direction_list[3])
    }
  }
  return(polygon_data)
}

# This function combines the outputs from add_points_aspect() and add_polygon_aspect()
combine_aspect_func <- function(data){
  point_aspect <- add_points_aspect(data)
  polygon_aspect <- add_polygon_aspect(data)
  combined_data <- rbind(point_aspect, polygon_aspect)
  return(combined_data)
}

################################################################################
# FUNCTIONS FOR ADDING LANDCOVER
################################################################################


# Adding point terrain to dataset using LCDB5
add_point_terrain <- function(data){
  points_data <- data[is.na(data$polygon_index), ]
  points_data$LandCvr <- rep(-9999, dim(points_data)[1])
  points_data$LandCvr2 <- rep(-9999, dim(points_data)[1])
  points_data$LandCvr3 <- rep(-9999, dim(points_data)[1]) 

  ### Separate points/spatial points into dataset year brackets 
  lcdb_points_data <- points_data[points_data$Year >= 1996,]
  lcdb_spatial_points <- st_as_sf(x = lcdb_points_data, coords = c("Lon", "Lat"),crs = crs(lcdb5))
  lcdb_spatial_points <- as(lcdb_spatial_points, "Spatial")  
  lcdb5 <- as(lcdb5,"Spatial")
  extracted_terrain <- over(lcdb_spatial_points, lcdb5)   ### get landcover data which overlaps with fire point
  lcdb_points_data[lcdb_points_data$Year>=2019,'LandCvr'] <- extracted_terrain[lcdb_points_data$Year>=2019,'Name_2018']
  lcdb_points_data[(lcdb_points_data$Year>=2012) & (lcdb_points_data$Year<2019),'LandCvr'] <- extracted_terrain[(lcdb_points_data$Year>=2012) & (lcdb_points_data$Year<2019),'Name_2012']
  lcdb_points_data[(lcdb_points_data$Year>=2008) & (lcdb_points_data$Year<2012),'LandCvr'] <- extracted_terrain[(lcdb_points_data$Year>=2008) & (lcdb_points_data$Year<2012),'Name_2008']
  lcdb_points_data[(lcdb_points_data$Year>=2001) & (lcdb_points_data$Year<2008),'LandCvr'] <- extracted_terrain[(lcdb_points_data$Year>=2001) & (lcdb_points_data$Year<2008),'Name_2001']
  lcdb_points_data[(lcdb_points_data$Year>=1996) & (lcdb_points_data$Year<2001),'LandCvr'] <- extracted_terrain[(lcdb_points_data$Year>=1996) & (lcdb_points_data$Year<2001),'Name_1996']
  
  vegcover_points_data <- points_data[ (points_data$Year >= 1980)&(points_data$Year < 1996),]
  vegcover_spatial_points <- st_as_sf(x = vegcover_points_data, coords = c("Lon", "Lat"),crs = crs(lcdb5))
  vegcover_spatial_points <- as(vegcover_spatial_points, "Spatial") 
  vegcover1980 <- as(vegcover1980,"Spatial")
  extracted_terrain <- over(vegcover_spatial_points, vegcover1980)   ### get landcover data which overlaps with fire point
  vegcover_points_data$LandCvr <- extracted_terrain$VEG_DESCRI

  vegcoverpot_points_data <- points_data[points_data$Year < 1980,]
  vegcoverpot_spatial_points <- st_as_sf(x = vegcoverpot_points_data, coords = c("Lon", "Lat"),crs = crs(lcdb5))
  vegcoverpot_spatial_points <- as(vegcoverpot_spatial_points, "Spatial")  
  vegcoverpot <- as(vegcoverpot,"Spatial")
  extracted_terrain <- over(vegcoverpot_spatial_points, vegcoverpot)   ### get landcover data which overlaps with fire point
  vegcoverpot_points_data$LandCvr <- extracted_terrain$Vege_type
  
  points_data <- rbind(lcdb_points_data, vegcover_points_data, vegcoverpot_points_data)
  return(points_data)
}  



# This function adds the landcover to the polygon data 
add_polygon_terrain <- function(data){
  polygon_data <- data[!is.na(data$polygon_index), ]
  polygon_data$LandCvr <- rep(-9999, dim(polygon_data)[1])
  polygon_data$LandCvr2 <- rep(-9999, dim(polygon_data)[1])
  polygon_data$LandCvr3 <- rep(-9999, dim(polygon_data)[1])
  
  lcdb_polygon_data <- polygon_data[polygon_data$Year >= 1996,]
  lcdb_polygon_geometries <- merge(lcdb_polygon_data,polygons, by.x='polygon_index', by.y='polyID')
  lcdb_polygons_projected <- st_transform(st_as_sf(lcdb_polygon_geometries), crs = crs(lcdb5))
  sf::sf_use_s2(FALSE)  ## To stop error (Loop 0 is not valid: Edge 5 has duplicate vertex with edge 8)
  extracted_terrain <- st_intersection(lcdb_polygons_projected, lcdb5)
  sf::sf_use_s2(TRUE)
  extracted_terrain$overlap_area <- st_area(extracted_terrain)
  extracted_terrain[extracted_terrain$Year>=2019 & !is.na(extracted_terrain$Year),'landcvr_year'] <- 
    extracted_terrain[extracted_terrain$Year>=2019 & !is.na(extracted_terrain$Year),]$Name_2018
  extracted_terrain[extracted_terrain$Year>= 2012 & extracted_terrain$Year<= 2018 & !is.na(extracted_terrain$Year),'landcvr_year']<-
    extracted_terrain[extracted_terrain$Year>= 2012 & extracted_terrain$Year<= 2018 & !is.na(extracted_terrain$Year),]$Name_2012
  extracted_terrain[extracted_terrain$Year>= 2008 & extracted_terrain$Year<= 2011 & !is.na(extracted_terrain$Year),'landcvr_year']<-
    extracted_terrain[extracted_terrain$Year>= 2008 & extracted_terrain$Year<= 2011 & !is.na(extracted_terrain$Year),]$Name_2008
  extracted_terrain[extracted_terrain$Year>= 2007 & extracted_terrain$Year<= 2001 & !is.na(extracted_terrain$Year),'landcvr_year']<-
    extracted_terrain[extracted_terrain$Year>= 2007 & extracted_terrain$Year<= 2001 & !is.na(extracted_terrain$Year),]$Name_2001
  extracted_terrain[extracted_terrain$Year>= 1996 & extracted_terrain$Year<= 2000 & !is.na(extracted_terrain$Year),'landcvr_year']<-
    extracted_terrain[extracted_terrain$Year>= 1996 & extracted_terrain$Year<= 2000 & !is.na(extracted_terrain$Year),]$Name_1996
  extracted_terrain_ordered <- extracted_terrain[rev(order(extracted_terrain$overlap_area)),c('ID','overlap_area','landcvr_year')]
  for (ID in lcdb_polygon_data$ID){
    lcdb_polygon_data[lcdb_polygon_data$ID==ID, 'LandCvr']<- 
      extracted_terrain_ordered[extracted_terrain_ordered$ID==ID,]$landcvr_year[1]
    if (length(extracted_terrain_ordered[extracted_terrain_ordered$ID==ID,]$landcvr_year) >= 2){ 
      lcdb_polygon_data[lcdb_polygon_data$ID==ID, 'LandCvr2']<- 
        extracted_terrain_ordered[extracted_terrain_ordered$ID==ID,]$landcvr_year[2]    
    }
    if (length(extracted_terrain_ordered[extracted_terrain_ordered$ID==ID,]$landcvr_year) >= 3){ 
      lcdb_polygon_data[lcdb_polygon_data$ID==ID, 'LandCvr3']<- 
        extracted_terrain_ordered[extracted_terrain_ordered$ID==ID,]$landcvr_year[3] 
    }
  }

  vegcover_polygon_data <- polygon_data[polygon_data$Year >= 1980 & polygon_data$Year < 1996,]
  vegcover_polygon_geometries <- merge(vegcover_polygon_data,polygons, by.x='polygon_index', by.y='polyID')
  vegcover_polygons_projected <- st_transform(st_as_sf(vegcover_polygon_geometries), crs = crs(lcdb5))
  sf::sf_use_s2(FALSE)  ## To stop error (Loop 0 is not valid: Edge 5 has duplicate vertex with edge 8)
  extracted_terrain <- st_intersection(vegcover_polygons_projected, lcdb5)
  sf::sf_use_s2(TRUE)
  extracted_terrain$overlap_area <- st_area(extracted_terrain)
  extracted_terrain[extracted_terrain$Year>=2019 & !is.na(extracted_terrain$Year),'landcvr_year'] <- 
    extracted_terrain[extracted_terrain$Year>=2019 & !is.na(extracted_terrain$Year),]$Name_2018
  extracted_terrain[extracted_terrain$Year>= 2012 & extracted_terrain$Year<= 2018 & !is.na(extracted_terrain$Year),'landcvr_year']<-
    extracted_terrain[extracted_terrain$Year>= 2012 & extracted_terrain$Year<= 2018 & !is.na(extracted_terrain$Year),]$Name_2012
  extracted_terrain[extracted_terrain$Year>= 2008 & extracted_terrain$Year<= 2011 & !is.na(extracted_terrain$Year),'landcvr_year']<-
    extracted_terrain[extracted_terrain$Year>= 2008 & extracted_terrain$Year<= 2011 & !is.na(extracted_terrain$Year),]$Name_2008
  extracted_terrain[extracted_terrain$Year>= 2007 & extracted_terrain$Year<= 2001 & !is.na(extracted_terrain$Year),'landcvr_year']<-
    extracted_terrain[extracted_terrain$Year>= 2007 & extracted_terrain$Year<= 2001 & !is.na(extracted_terrain$Year),]$Name_2001
  extracted_terrain[extracted_terrain$Year>= 1996 & extracted_terrain$Year<= 2000 & !is.na(extracted_terrain$Year),'landcvr_year']<-
    extracted_terrain[extracted_terrain$Year>= 1996 & extracted_terrain$Year<= 2000 & !is.na(extracted_terrain$Year),]$Name_1996
  extracted_terrain_ordered <- extracted_terrain[rev(order(extracted_terrain$overlap_area)),c('ID','overlap_area','landcvr_year')]
  for (ID in vegcover_polygon_data$ID){
    vegcover_polygon_data[vegcover_polygon_data$ID==ID, 'LandCvr']<- 
      extracted_terrain_ordered[extracted_terrain_ordered$ID==ID,]$landcvr_year[1]
    if (length(extracted_terrain_ordered[extracted_terrain_ordered$ID==ID,]$landcvr_year) >= 2){ 
      vegcover_polygon_data[vegcover_polygon_data$ID==ID, 'LandCvr2']<- 
        extracted_terrain_ordered[extracted_terrain_ordered$ID==ID,]$landcvr_year[2]    
    }
    if (length(extracted_terrain_ordered[extracted_terrain_ordered$ID==ID,]$landcvr_year) >= 3){ 
      vegcover_polygon_data[vegcover_polygon_data$ID==ID, 'LandCvr3']<- 
        extracted_terrain_ordered[extracted_terrain_ordered$ID==ID,]$landcvr_year[3] 
    }
  } 
 
  vegcoverpot_polygon_data <- polygon_data[polygon_data$Year < 1980,]
  vegcoverpot_polygon_geometries <- merge(vegcoverpot_polygon_data,polygons, by.x='polygon_index', by.y='polyID')
  vegcoverpot_polygons_projected <- st_transform(st_as_sf(vegcoverpot_polygon_geometries), crs = crs(lcdb5))
  sf::sf_use_s2(FALSE)  ## To stop error (Loop 0 is not valid: Edge 5 has duplicate vertex with edge 8)
  extracted_terrain <- st_intersection(vegcoverpot_polygons_projected, lcdb5)
  sf::sf_use_s2(TRUE)
  extracted_terrain$overlap_area <- st_area(extracted_terrain)
  extracted_terrain[extracted_terrain$Year>=2019 & !is.na(extracted_terrain$Year),'landcvr_year'] <- 
    extracted_terrain[extracted_terrain$Year>=2019 & !is.na(extracted_terrain$Year),]$Name_2018
  extracted_terrain[extracted_terrain$Year>= 2012 & extracted_terrain$Year<= 2018 & !is.na(extracted_terrain$Year),'landcvr_year']<-
    extracted_terrain[extracted_terrain$Year>= 2012 & extracted_terrain$Year<= 2018 & !is.na(extracted_terrain$Year),]$Name_2012
  extracted_terrain[extracted_terrain$Year>= 2008 & extracted_terrain$Year<= 2011 & !is.na(extracted_terrain$Year),'landcvr_year']<-
    extracted_terrain[extracted_terrain$Year>= 2008 & extracted_terrain$Year<= 2011 & !is.na(extracted_terrain$Year),]$Name_2008
  extracted_terrain[extracted_terrain$Year>= 2007 & extracted_terrain$Year<= 2001 & !is.na(extracted_terrain$Year),'landcvr_year']<-
    extracted_terrain[extracted_terrain$Year>= 2007 & extracted_terrain$Year<= 2001 & !is.na(extracted_terrain$Year),]$Name_2001
  extracted_terrain[extracted_terrain$Year>= 1996 & extracted_terrain$Year<= 2000 & !is.na(extracted_terrain$Year),'landcvr_year']<-
    extracted_terrain[extracted_terrain$Year>= 1996 & extracted_terrain$Year<= 2000 & !is.na(extracted_terrain$Year),]$Name_1996
  extracted_terrain_ordered <- extracted_terrain[rev(order(extracted_terrain$overlap_area)),c('ID','overlap_area','landcvr_year')]
  for (ID in vegcoverpot_polygon_data$ID){
    vegcoverpot_polygon_data[vegcoverpot_polygon_data$ID==ID, 'LandCvr']<- 
      extracted_terrain_ordered[extracted_terrain_ordered$ID==ID,]$landcvr_year[1]
    if (length(extracted_terrain_ordered[extracted_terrain_ordered$ID==ID,]$landcvr_year) >= 2){ 
      vegcoverpot_polygon_data[vegcoverpot_polygon_data$ID==ID, 'LandCvr2']<- 
        extracted_terrain_ordered[extracted_terrain_ordered$ID==ID,]$landcvr_year[2]    
    }
    if (length(extracted_terrain_ordered[extracted_terrain_ordered$ID==ID,]$landcvr_year) >= 3){ 
      vegcoverpot_polygon_data[vegcoverpot_polygon_data$ID==ID, 'LandCvr3']<- 
        extracted_terrain_ordered[extracted_terrain_ordered$ID==ID,]$landcvr_year[3] 
    }
  } 
  
  polygon_data <- rbind(lcdb_polygon_data, vegcover_polygon_data, vegcoverpot_polygon_data)
  return(polygon_data)
}


add_fueltype <- function(data){     # Map from the landcover to get a fueltype
  FT_mapping$fuel_type <- as.character(FT_mapping$fuel_type)
  FT_mapping$land_cover_type <- as.character(FT_mapping$land_cover_type)
  
  data <- left_join(data, FT_mapping[,c('land_cover_type', 'fuel_type')], by = c("LandCvr" = "land_cover_type"))
  data$FuelType <- data$fuel_type
  data$fuel_type <- NULL
  return(data)
  }




# This function outputs the outputs from add_point_terrain and add_polygon_terrain.
combine_landcover_func <- function(data){
  add_point <- add_point_terrain(data)
  add_polygon <- add_polygon_terrain(data)  
  combined_data <- rbind(add_point, add_polygon)
  combined_data <- add_fueltype(combined_data) 
  return(combined_data)
}





################################################################################
# FUNCTIONS FOR ADDING LANDFORM
################################################################################

# This function adds the point landform to the data set by looping though individual fires
add_point_landform <- function(data){
  points_data <- data[is.na(data$polygon_index), ]
  points_data$Landform <- rep(-9999, dim(points_data)[1])
  points_data$Landform2 <- rep(-9999, dim(points_data)[1])
  points_data$Landform3 <- rep(-9999, dim(points_data)[1])
  landform_raster <- get_tiff_files_landform()
  long_lat_range <- get_long_lat_range(landform_raster)
  long_lat <- data.frame(long = points_data$Lon, lat = points_data$Lat) 
  spatial_points <- st_as_sf(x = long_lat, coords = c("long", "lat"),crs = "+proj=longlat +datum=WGS84 +no_defs")
  spatial_points <- as(spatial_points, "Spatial")   
  for (rast in 1:dim(long_lat_range)[1]){  ###loop through raster files and get elevation for all fire points overlapping with that raster file###
    in_rast_range <- (long_lat$long >= long_lat_range$longitude_min[rast]
                      & long_lat$long <= long_lat_range$longitude_max[rast]
                      & long_lat$lat >= long_lat_range$latitude_min[rast]
                      & long_lat$lat <= long_lat_range$latitude_max[rast])
    current_raster <- landform_raster[[rast]]
    extracted_landform <- terra::extract(current_raster, spatial_points)
    points_data$Landform[in_rast_range] <- extracted_landform[in_rast_range]
  }
  return(points_data)
}



# This function adds the polygon landform to the dataset
add_polygon_landform <- function(data){
  polygon_data <- data[!is.na(data$polygon_index), ]
  polygon_geometries <- merge(polygon_data,polygons, by.x='polygon_index', by.y='polyID')
  polygons_projected <- st_transform(st_as_sf(polygon_geometries), crs( "+proj=longlat +datum=WGS84 +no_defs"))
  polygon_data$Landform <- rep(-9999, dim(polygon_data)[1])
  polygon_data$Landform2 <- rep(-9999, dim(polygon_data)[1])
  polygon_data$Landform3 <- rep(-9999, dim(polygon_data)[1])
  landform_raster <- get_tiff_files_landform()   ### 64 raster layers 
  long_lat_landform <- get_long_lat_range(landform_raster)
  long_lat_polygons <- data.frame(long = polygon_data$Lon,lat = polygon_data$Lat) 
  
  for (index in 1:dim(polygon_data)[1]){
    required_landform <- long_lat_landform[long_lat_landform$longitude_min <= long_lat_polygons$long[index] 
                                             & long_lat_landform$longitude_max >= long_lat_polygons$long[index] 
                                             & long_lat_landform$latitude_min <= long_lat_polygons$lat[index] 
                                             & long_lat_landform$latitude_max >= long_lat_polygons$lat[index], ]
    
    if (dim(required_landform)[1]>0){
      raster_index <- as.numeric(required_landform$index[1])
      current_raster <- landform_raster[[raster_index]]
      extracted_landform <- terra::extract(current_raster, polygons_projected[index,])
      landform_list <- as.data.frame(table(extracted_landform))
      landform_list <- landform_list[order(landform_list$Freq, decreasing=T), ]
      if(is.null(dim(landform_list)[1]) == T){
        next
      }
      if (is.na(landform_list$extracted_landform[1]) == F){
        polygon_data$Landform[index] <- as.character(landform_list$extracted_landform[1])
      }
      if (is.na(landform_list$extracted_landform[2]) == F){
        polygon_data$Landform2[index] <- as.character(landform_list$extracted_landform[2])
      }
      if (is.na(landform_list$extracted_landform[3]) == F){
        polygon_data$Landform3[index] <- as.character(landform_list$extracted_landform[3])
      }
    }
  }  
  return(polygon_data)
}

# This function is the crosswalk for the landform values
landform_classification <- function(data){
  data = ifelse(data == 1, "Ridge",
                ifelse(data == 2, "Shoulder",
                       ifelse(data == 3, "Valley",
                              ifelse(data == 4, "Footslope",
                                     ifelse(data == 5, "Backslope",
                                            ifelse(data == 6, "Channel",
                                                   ifelse(data == 7, "L.Hollow",
                                                          ifelse(data == 8, "Spur",
                                                                 ifelse(data == 9, "Terrace",
                                                                        ifelse(data == 10, "Plateau", "-9999"))))))))))
  return(data)
}

# This function combines the outputs from add_point_landform() and 
# add_polygon_landform(). It also changes the numerical landform values
# to string labels
combine_landform_func <- function(data){
  add_point_landform <- add_point_landform(data)
  add_polygon_landform <- add_polygon_landform(data)
  combined_data <- rbind(add_point_landform, add_polygon_landform)
  combined_data$Landform <- landform_classification(combined_data$Landform)
  combined_data$Landform2 <- landform_classification(combined_data$Landform2)
  combined_data$Landform3 <- landform_classification(combined_data$Landform3)
  return(combined_data)
}



################################################################################
# LOADING NECESSARY RASTERS 
################################################################################

# Please download the raster/shapefiles in the projection mentioned. Else the
# program might crash, or the extracted values will be incorrect. Also, change
# the directory to where your raster/shapefiles are stored. Note: the directory
# is the folder where your raster/shapefiles are located, not the raster/shapefiles
# themselves.

### ELEVATION 

# Download north island raster: 
# https://lris.scinfo.org.nz/layer/48131-nzdem-north-island-25-metre/metadata/ 

# Download south island raster: 
# https://lris.scinfo.org.nz/layer/48127-nzdem-south-island-25-metre/ 

get_tiff_files_dem25 <- function(){
  north_island_rastlist <- list.files(path = "north-island-25m", 
                                      pattern='tif$', all.files=T, full.names=T) # Has to be in WGS84 projection
  south_island_rastlist <- list.files(path = "south-island-25m", 
                                      pattern='tif$', all.files=T, full.names=T) # Has to be in WGS84 projection
  north_island_rasters <- lapply(north_island_rastlist, raster)
  south_island_rasters <- lapply(south_island_rastlist, raster)
  all_rasters <- do.call(c, list(north_island_rasters, south_island_rasters))
  return(all_rasters)
}

### SLOPE

# Download slope: 
# https://lris.scinfo.org.nz/layer/48081-lenz-slope/ 

lenz_slope <- list.files(path = "lris-lenz-slope-GTiff",
                         pattern='tif$', all.files=T, full.names=T) # Has to be in WGS84 projection
lenz_slope <- lapply(lenz_slope, raster)

### ASPECT

# Note: For aspect we have to download the raster in NZGD49 projection and convert
# it to WGS84. We cannot download the aspect raster projected in WGS84 directly from
# the LRIS website because they are wrong. Depending on the projection, the min max 
# aspect changes and is not between 0-360. The only projection that has the correct
# aspect value is the NZGD49. Hence, we have to manually re-project the NZGD49 to
# the projection we want.

# Download aspect: 
# https://lris.scinfo.org.nz/layer/105706-nzenvds-aspect-degrees-v10/

aspect_layer <- list.files(path = "lris-nzenvds-aspect-degrees-v10-GTiff_NZGD49",
                           pattern='tif$', all.files=T, full.names=T) # Has to be in NZGD49 projection
aspect_layer <- lapply(aspect_layer, raster)
reprojected_aspect_layer <- projectRaster(aspect_layer[[1]], crs = 4326) # Re-projecting aspect layer to WGS84(takes 10mins ish)


### LAND COVER

# Download lcdb5:
# https://lris.scinfo.org.nz/layer/104400-lcdb-v50-land-cover-database-version-50-mainland-new-zealand/metadata/ 

lcdb5 <- st_read("LCDB5", "lcdb-v50-land-cover-database-version-50-mainland-new-zealand") # Has to be in WGS84 projection

###if fires prior to 1996 ###

vegcover1980 <- st_read("lris-vegetative-cover-map-of-new-zealand-SHP", "vegetative-cover-map-of-new-zealand") # Has to be in WGS84 projection
vegcover1980 <- st_transform(vegcover1980, crs=4326) # Re-projecting aspect layer to WGS84(takes 10mins ish)


###if fires prior to 1980###

vegcoverpot <- st_read("lris-potential-vegetation-of-new-zealand-SHP", "potential-vegetation-of-new-zealand") # Has to be in WGS84 projection
vegcoverpot <- st_transform(vegcoverpot, crs=4326) # Re-projecting aspect layer to WGS84(takes 10mins ish)

###mapping for fueltype###
FT_mapping <- read_excel('landcover_to_fueltype.xlsx')

### LANDFORM

# Download north island landform:
# https://lris.scinfo.org.nz/layer/48334-land-elements-north-island/ 

# Download south island landform:
# https://lris.scinfo.org.nz/layer/48335-land-elements-south-island/ 

get_tiff_files_landform <- function(){
  north_island_rastlist <- list.files(path = "lris-land-elements-north-island-GTiff", 
                                      pattern='tif$', all.files=T, full.names=T) # Has to be in WGS84 projection
  south_island_rastlist <- list.files(path = "lris-land-elements-south-island-GTiff", 
                                      pattern='tif$', all.files=T, full.names=T) # Has to be in WGS84 projection
  north_island_rasters <- lapply(north_island_rastlist, raster)
  south_island_rasters <- lapply(south_island_rastlist, raster)
  all_rasters <- do.call(c, list(north_island_rasters, south_island_rasters))
  return(all_rasters)
}

################################################################################
# COMBINING ALL PREVIOUS FUNCTIONS
################################################################################

# This is the main function that combines all function from above and wrangles
# the dataset as well as adding the desired features. When you call main()
# your annual data will be cleaned and added to the existing fires csv.

square_polygon <- find_square_polygon(polygons)
polygons <- remove_square_polygon(polygons,square_polygon)
points <- remove_square_polygon_points(points, square_polygon)
data <- combine_points_polygons(points, polygons)
print('Clean data complete')
data <- populate_func(data)
print('Fire record data populated')
add_elevation <- combine_elevation_func(data)
print('Add elevation complete')
add_slope <- combine_slope_func(add_elevation)
print('Add slope complete')
add_aspect <-combine_aspect_func(add_slope)
print('Add aspect complete')
add_landcover <- combine_landcover_func(add_aspect)
print('Add landcover complete')
add_landform <- combine_landform_func(add_landcover)
print('Add landform complete')
final_data <- add_landform
final_data <- final_data[order(as.numeric(rownames(final_data))),]
final_data[is.na(final_data)] <- -9999 # convert all NA value to -9999
print('final data complete')

final_data_csv <- subset(final_data, select = -c(polygon_index)) # remove polygon index column
write.csv(final_data_csv, paste0("FODENV_data_",format(Sys.Date(),'%y%m%d'),".csv"), row.names = F) # Change directory to where you would like to save the final dataset
  
final_data_points <- final_data[final_data$polygon_index==-9999,]
final_data_points <- SpatialPointsDataFrame(SpatialPoints(final_data_points[c("X","Y")]), final_data_points)
final_data_points <-  subset(final_data_points, select = -c(polygon_index)) # remove polygon index column
names(final_data_points) <- strtrim(names(final_data_points),10)
  
final_data_polygons <- final_data[final_data$polygon_index!=-9999,]
final_data_polygons <- merge(final_data_polygons,polygons, by.x='polygon_index', by.y='polyID')
final_data_polygons <-  subset(final_data_polygons, select = -c(polygon_index)) # remove polygon index column
names(final_data_polygons) <- strtrim(names(final_data_polygons),10)
  
st_write(st_as_sf(final_data_points), dsn = "FODENV_data_shp" , layer = paste0('points_slopedirfix',format(Sys.Date(),'%y%m%d')), driver="ESRI Shapefile",check_exists=TRUE, overwrite_layer=TRUE)
st_write(final_data_polygons, dsn = "FODENV_data_shp" , layer = paste0('polygons_slopedirfix',format(Sys.Date(),'%y%m%d')), driver="ESRI Shapefile",check_exists=TRUE, overwrite_layer=TRUE)
  
  




