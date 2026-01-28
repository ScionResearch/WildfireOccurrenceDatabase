# -*- coding: utf-8 -*-
"""
Created on Thu Feb 20 13:32:03 2025

@author: KielyL


Create input file for the FOD code. The main input source is FENZ but this will also deal with DOC and Scion data. 
If a new data source is being used then create a section for this. 

The general outline of the code for each new data source is:
    1. Read in data, check data
    2. Get all the required columns for the R code (see below)
    3. Check if the data contains the same fires as the previous sources. If yes, merge into one record.If not, append as new record. 

The columns needed for the Rcode which runs next are:
'Source','CADNumber', 'XCoord', 'YCoord','Day','Month','Year','Hour','Minute','fy','VegBurnAreaHa','HeatSource','FENZDistrictName'

The FENZ and DOC data are set up for points and polgon inputs. The Scion data is set up for only points input. 

Comment out any sections which are not needed. 


"""


import geopandas as gpd
import pandas as pd
import numpy as np
import pyproj
from pyproj import Transformer
import matplotlib.pyplot as plt
from geopandas import GeoDataFrame
from shapely.geometry import Point
from datetime import datetime

data_path = ""

###Read in the FENZ file (cleaned version)###
###Get required columns ###
###Create one geopandas file with point or polygon geometry###
FENZ_points = pd.read_csv(data_path + "FENZ_data.csv")
FENZ_polygon = gpd.read_file(data_path + "FENZ_data.gdb", layer="Burn_Areas" )


### check for duplicate fires (same CADNumber) ###
FENZ_points.drop_duplicates(subset=['CADNumber'], inplace=True)
FENZ_polygon.drop_duplicates(subset=['CADNumber'], inplace=True)


###First work on all data as points###
###Subset columns that are needed and add Source and Date and polyID###
FENZ_points = FENZ_points[['CADNumber', 'XCoord', 'YCoord','Day','Month','Year',\
                           'Hour','Minute','fy','VegBurnAreaha','HeatSource','FENZDistrictName' ]]
FENZ_points['Source'] = 'FENZ'
FENZ_points['Date'] = pd.to_datetime(dict(year=FENZ_points['Year'], month=FENZ_points['Month'], day=FENZ_points['Day']), format = '%Y%m%d')
FENZ_points['fbVegDesc'] = np.nan
FENZ_points['CADoverlap'] = np.nan
FENZ_points['MapConfid'] = 1

### Create geodataframe of points data ###
geometry = [Point(xy) for xy in zip(FENZ_points.XCoord, FENZ_points.YCoord)]
FENZ_points_geo = GeoDataFrame(FENZ_points, crs = FENZ_polygon.crs, geometry = geometry )


###Now add polygon geometries for those fires###
###Add polyID to polygon file and filter to be only ID and geometry ###
FENZ_polygon['polyID'] = FENZ_polygon['CADNumber']
FENZ_polygon = FENZ_polygon[['polyID','geometry']]


###Create geodataframe of all records with polygon data available with the polygon geometry###
FENZ_polygon_geo = GeoDataFrame(FENZ_points_geo.merge(FENZ_polygon, left_on='CADNumber', right_on='polyID'))
FENZ_polygon_geo = FENZ_polygon_geo[['CADNumber', 'XCoord', 'YCoord', 'Day', 'Month', 'Year', 'Hour',
       'Minute', 'fy', 'VegBurnAreaha', 'HeatSource', 'FENZDistrictName',
       'polyID', 'Source', 'Date', 'fbVegDesc', 'CADoverlap', 'MapConfid','geometry_y']]
FENZ_polygon_geo = FENZ_polygon_geo.rename(columns = { 'geometry_y':'geometry'})
FENZ_polygon_geo = FENZ_polygon_geo.set_geometry('geometry')

###Drop records with polygon data available from points geodataframe ###
FENZ_points_geo = FENZ_points_geo.drop(FENZ_points_geo[FENZ_points_geo['CADNumber'].isin(FENZ_polygon_geo['polyID'])].index)

###Merge rows with polygon geometries back in###
FENZ = GeoDataFrame(pd.concat([FENZ_points_geo, FENZ_polygon_geo], ignore_index=True), crs = FENZ_points_geo.crs)

###remove fires with location outside NZ boundary according to FENZ district map (plus buffer) ###
FENZ_reg = gpd.read_file('FENZ_Regions',layer = 'FENZ_Regions')
FENZ_reg.to_crs(crs=FENZ.crs)
limits = FENZ_reg.total_bounds
FENZ = FENZ[(FENZ['XCoord']>limits[0]-100000)&(FENZ['XCoord']<limits[2]+100000)&(FENZ['YCoord']>limits[1]-100000)&(FENZ['YCoord']<limits[3]+100000)]


###Use FENZ regions shapefile to get the region, overwrite the region from the records ###
FENZ_region_points = FENZ[['CAD']].set_geometry([Point(xy) for xy in zip(FENZ['XCoord'], FENZ['YCoord'])])
FENZ_region_points = FENZ_region_points.set_crs(FENZ.crs)
FENZ_region_points = gpd.sjoin(FENZ_region_points, FENZ_reg, how='left')[['CAD','NRFA_Regio']]
FENZ['FENZDistrictName'] = FENZ_region_points['NRFA_Regio']


###Create check point for fires larger than 1000 Ha. These should be checked - first online to see if ###
###a large fire occured on this date and region (and the reported size) then with FENZ if there are discrepencies ###
###if areas are incorrect then manually change below (code will need to be changed for different inputs) ###
print('The following fires are greater than 1000 Ha in size. These should be checked - first online to see if \
  a large fire occured on this date and region (and the reported size) then with FENZ if there are discrepencies')
print(FENZ[FENZ['VegBurnAreaha']>1000][['CADNumber','VegBurnAreaha','Date','FENZDistrictName','XCoord','YCoord' ]])

###records that need to be changed and removed by FENZ reccomendations ###

### Up to 2022 ###
FENZ.loc[FENZ['CADNumber']== 'F1813605','VegBurnAreaha'] = 7
FENZ.loc[FENZ['CADNumber']== 'F2245608','VegBurnAreaha'] = 1661
FENZ.loc[FENZ['CADNumber']== 'F2041505','VegBurnAreaha'] = 1
FENZ.loc[FENZ['CADNumber']== 'F3088958','VegBurnAreaha'] = 5033
FENZ.loc[FENZ['CADNumber']== 'F1787458','VegBurnAreaha'] = 1
FENZ.loc[FENZ['CADNumber']== 'M146493','VegBurnAreaha'] = 1
FENZ.loc[FENZ['CADNumber']== 'F1590278','VegBurnAreaha'] = 4
FENZ.loc[FENZ['CADNumber']== 'F1559850','VegBurnAreaha'] = 10
FENZ.loc[FENZ['CADNumber']== 'M363257','VegBurnAreaha'] = 1
FENZ.loc[FENZ['CADNumber']== 'F3392215','VegBurnAreaha'] = 2338
FENZ.loc[FENZ['CADNumber']== 'M618180','VegBurnAreaha'] = 0
FENZ.loc[FENZ['CADNumber']== 'F1769150','VegBurnAreaha'] = 2
FENZ.loc[FENZ['CADNumber']== 'F1211609','VegBurnAreaha'] = 1524
FENZ.loc[FENZ['CADNumber']== 'F2400830','VegBurnAreaha'] = 1315
FENZ.loc[FENZ['CADNumber']== 'M548071','VegBurnAreaha'] = 1400
FENZ.loc[FENZ['CADNumber']== 'F2852547','VegBurnAreaha'] = 134
FENZ.loc[FENZ['CADNumber']== 'M025161','VegBurnAreaha'] = 2600
FENZ.loc[FENZ['CADNumber']== 'M025197','VegBurnAreaha'] = 5600
FENZ.loc[FENZ['CADNumber']== 'M022698','VegBurnAreaha'] = 220


FENZ = FENZ.drop(FENZ.loc[FENZ['CADNumber']== 'F2060537'].index)
FENZ = FENZ.drop(FENZ.loc[FENZ['CADNumber']== 'F1988599'].index)
FENZ = FENZ.drop(FENZ.loc[FENZ['CADNumber']== 'F1569084'].index)
FENZ = FENZ.drop(FENZ.loc[FENZ['CADNumber']== 'F2016083'].index)
FENZ = FENZ.drop(FENZ.loc[FENZ['CADNumber']== 'F2247200'].index)
FENZ = FENZ.drop(FENZ.loc[FENZ['CADNumber']== 'M463916'].index)



###If FENZ is the only data being added to the FOD then save and use files at this step ###
print('Save FENZ records to:'+ data_path+'FOD_input_records_'+datetime.today().strftime('%Y-%m-%d')+'_FENZ.csv')
FENZ_csv = FENZ.drop('geometry', axis=1)
FENZ_polygon = FENZ_polygon_geo[['polyID','geometry']]

FENZ_csv.to_csv(data_path+'FOD_input_records_'+datetime.today().strftime('%Y-%m-%d')+'_FENZ.csv')
FENZ_polygon.to_file(data_path+'/FOD_input_records_'+datetime.today().strftime('%Y-%m-%d'), layer = "FENZ_input_polygons", driver='ESRI Shapefile')





###Read in DOC files ###
###May be multiple files, read in and plot and check data ###
###Should be in CRS NZTM. If not put into this crs###
doc_fires_poly = gpd.read_file(data_path+'DOC_data/', layer = 'layer1')
doc_fires_points1 = gpd.read_file(data_path+'DOC_data/', layer = "layer2"  )
doc_fires_points2 = gpd.read_file(data_path+'DOC_data/', layer = "layer3")


###For each file check data and column names and pull out columns we want###
###Create extra ID column to match polygons back with points data###
#print(doc_fires_poly.columns.values)
doc_fires_poly['polyID'] = np.arange(1, len(doc_fires_poly)+1).astype(str)
#print(doc_fires_poly.iloc[1,:].to_string())
file1_data = doc_fires_poly[['polyID','ICAD_Numbe','Start_Date','CauseClass',\
                              'TM_North','TM_East','Ha_Burnt','VegeDescr', 'geometry']]
file1_data = file1_data.rename(columns={'ICAD_Numbe':'CADNumber','CauseClass':'HeatSource',\
                                        'TM_North':'YCoord','TM_East':'XCoord', \
                                        'Ha_Burnt':'VegBurnAreaha','VegeDescr':'fbVegDesc'})
file1_data['Date'] = pd.to_datetime(file1_data['Start_Date'], format = '%Y-%m-%d')


#print(doc_fires_points1.iloc[1,:].to_string())
file2_data = doc_fires_points1[['ICAD_No','Date_of_fi','Cause',\
                              'Area_of_Fi', 'geometry']]
file2_data = file2_data.rename(columns={'ICAD_No':'CADNumber', 'Date_of_fi':'Start_Date',\
                                        'Cause':'HeatSource', 'Area_of_Fi':'VegBurnAreaha'})
file2_data['Date'] = pd.to_datetime(file2_data['Start_Date'], format = '%Y-%m-%d')
file2_data['XCoord'] = file2_data.geometry.x
file2_data['YCoord'] = file2_data.geometry.y


#print(doc_fires_points2.iloc[1,:].to_string())
file3_data = doc_fires_points2[['ICAD_Numbe','Start_Date','CauseClass',\
                              'Ha_Burnt','VegeDescr', 'geometry']]
file3_data = file3_data.rename(columns={'ICAD_Numbe':'CADNumber','CauseClass':'HeatSource',\
                                        'Ha_Burnt':'VegBurnAreaha','VegeDescr':'fbVegDesc'})
file3_data['Date'] = pd.to_datetime(file3_data['Start_Date'], format = '%Y-%m-%d')
file3_data['XCoord'] = file3_data.geometry.x
file3_data['YCoord'] = file3_data.geometry.y


###Merge all DOC files into one and convert to FOD crs###
DOC = pd.concat([file1_data,file2_data,file3_data])
DOC = DOC.to_crs(crs=FENZ.crs)
DOC = DOC.reset_index()
DOC = DOC.drop('index', axis = 1)

###remove fires with no date or location###
DOC = DOC.dropna(subset=["Date"])
DOC = DOC.dropna(subset=["XCoord"])
DOC = DOC.dropna(subset=["YCoord"])
DOC = DOC.drop(DOC[DOC['XCoord']==0].index)
DOC = DOC.drop(DOC[DOC['YCoord']==0].index)


### check for duplicate fires (same location and date (same co-ordinates)) ###
DOC.drop_duplicates(subset=['XCoord','YCoord', 'Date'], inplace=True)

### check for duplicate fires (same location and date but different co-ordinates) ###
### this is needed because some fires may have been broken up and all included, which could lead to double counting area ###
### This is done in two ways. 1) look for X and Y coords the same and date and area the same (this removes double ups of ###
### points and polygons where the actual geometry may have changed). 2) look for records with geometries within 50m of ### 
### each other on the same day ###
### check for multiples of the same fire (same area and date and almost same location ) ###
DOC['XCoord_round'] = np.round(DOC['XCoord']/10)*10
DOC['YCoord_round'] = np.round(DOC['YCoord']/10)*10
DOC.drop_duplicates(subset=['XCoord_round','YCoord_round', 'Date', 'VegBurnAreaha'], inplace=True)
###duplicated rows can be found using DOC.loc[DOC.duplicated(subset=['XCoord_round','YCoord_round', 'Date', 'VegBurnAreaha'])]
DOC = DOC.drop('XCoord_round', axis = 1)
DOC = DOC.drop('YCoord_round', axis = 1)

### Add 50m buffer to allow for rounding of co-ordinates for points ###
DOC_50buff = DOC.copy()
DOC_50buff['geometry'] = DOC_50buff.geometry.buffer(50)
### find where the dataframe intersects with itself###
DOC_self_overlap = gpd.sjoin(DOC_50buff, DOC_50buff)
### remove where rows are intersecting with themselves to get a list of rows intersecting with other rows###
DOC_self_overlap = DOC_self_overlap[DOC_self_overlap.index!=DOC_self_overlap['index_right']]
### find instances where the date of two intersecting rows is the same ###
DOC_self_overlap_date = DOC_self_overlap[DOC_self_overlap['Date_left']==DOC_self_overlap['Date_right']]
### both rows in each intersection are in the dataframe and we want to get a list of only the second instance, then remove this from the DOC dataframe ###
DOC_self_overlap_date = DOC_self_overlap_date[DOC_self_overlap_date.index > DOC_self_overlap_date['index_right']]
DOC = DOC.drop(DOC_self_overlap_date.index)
DOC = DOC.reset_index()
DOC = DOC.drop('index', axis = 1)


###Add other required columns###
DOC['Source'] = 'DOC'
DOC['Day'] = DOC['Date'].dt.day
DOC['Month'] = DOC['Date'].dt.month
DOC['Year'] = DOC['Date'].dt.year
DOC['Hour'] = np.nan
DOC['Minute'] = np.nan
DOC.loc[DOC['Month']>=7,'fy'] = (DOC[DOC['Month']>=7]['Year']).astype(str) +'/'+ (DOC[DOC['Month']>=7]['Year']+1).astype(str)
DOC.loc[DOC['Month']<7,'fy'] = (DOC[DOC['Month']<7]['Year']-1).astype(str) +'/'+ (DOC[DOC['Month']<7]['Year']).astype(str)
DOC['MapConfid'] = 1

### Use FENZ regions file to assign FENZ region to fire. Want to do this based only on x/y point ###
FENZ_reg = gpd.read_file('FENZ_Regions',layer = 'FENZ_Regions')
FENZ_reg.to_crs(crs=FENZ.crs)
FENZ_reg = FENZ_reg[['NRFA_Regio', 'geometry']]

DOC_geom = DOC.geometry
DOC_points = DOC.set_geometry([Point(xy) for xy in zip(DOC['XCoord'], DOC['YCoord'])])
DOC_points = gpd.sjoin(DOC_points, FENZ_reg, how='left')
DOC_points = DOC_points.drop('index_right', axis = 1)
DOC_points = DOC_points.rename(columns={'NRFA_Regio':'FENZDistrictName'})
DOC = DOC_points.set_geometry(DOC_geom)

###remove fires with location outside NZ boundary according to FENZ regions map (plus buffer) ###
limits = FENZ_reg.total_bounds
DOC = DOC[(DOC['XCoord']>limits[0]-100000)&(DOC['XCoord']<limits[2]+100000)&(DOC['YCoord']>limits[1]-100000)&(DOC['YCoord']<limits[3]+100000)]


DOC = DOC.drop('Start_Date', axis = 1)
DOC = DOC.reset_index()
DOC = DOC.drop('index', axis = 1)

### Check if DOC points are already in FENZ points ###
### add a buffer to both FOD and DOC data to turn each point into a polygon (to check for overlap if location isn't exact) Set to 300m around each ###
FENZ_buff = FENZ.copy()
FENZ_buff['geometry'] = FENZ_buff.geometry.buffer(300)
DOC_buff = DOC.copy()
DOC_buff['geometry'] = DOC_buff.geometry.buffer(300)

### join datasets by overlapping geometries - Source is in both datasets so becomes Source_left (DOC) and Source_right (FENZ)###
### all rows with Source_right not a NaN are where there is overlap between the DOC fire and the FENZ fire ###
loc_overlap = gpd.sjoin(DOC_buff, FENZ_buff, how='left', predicate='intersects')
loc_overlap = loc_overlap.iloc[np.where(loc_overlap['Source_right'].notna())]
print('FENZ length:',np.shape(FENZ_buff)[0], ', DOC length:', np.shape(DOC_buff)[0], ', Location overlap (with 300m buffer) length:', np.shape(loc_overlap['Source_right'])[0])

### for all rows where there is an overlap spatially, check if the fires occured on the same date ###
locdate_overlap = loc_overlap.loc[loc_overlap['Date_left']==loc_overlap['Date_right']]   ### check date is the same 
locdate_overlap = locdate_overlap[~locdate_overlap.index.duplicated()]  ### remove duplicates (where a doc fire overlaps with two FOD fires)

DOC_new = DOC.drop(index=locdate_overlap.index)  ### drop the DOC rows which are in the overlap file. these are new records###
DOC_overlap = DOC.iloc[locdate_overlap.index]
print('DOC records with FENZ location and date overlap:',np.shape(DOC_overlap)[0], ', DOC records with no location and date overlap:',np.shape(DOC_new)[0])

###For records which are in DOC and FENZ we want to keep the DOC data, and remove the FENZ data
###Also add the FENZ CAD number to the CADoverlap column###
DOC_overlap['CADoverlap'] = locdate_overlap['CADNumber_right']
FENZ_noDOC = FENZ.drop(index = locdate_overlap['index_right'])

###Then merge the FENZ data without the DOC overlaps, the edited DOC overlaps, and the new DOC records into one file###
FENZ_noDOC = FENZ_noDOC.to_crs(FENZ.crs)
DOC_overlap = DOC_overlap.to_crs(FENZ.crs)
DOC_new = DOC_new.to_crs(FENZ.crs)

FENZ_DOC = pd.concat([FENZ_noDOC,DOC_overlap,DOC_new])

###If FENZ and DOC are the only data being added to the FOD then save and use files at this step ###
print('Save FENZ & DOC records to:'+ data_path+'FOD_input_records_'+datetime.today().strftime('%Y-%m-%d')+'_FENZDOC.csv')
FENZ_DOC_csv = FENZ_DOC.drop('geometry', axis=1)
FENZ_DOC_polygons = FENZ_DOC[(FENZ_DOC['geometry'].type=='Polygon') | (FENZ_DOC['geometry'].type=='MultiPolygon')]
FENZ_DOC_polygons = FENZ_DOC_polygons[['polyID','geometry']]

FENZ_DOC_csv.to_csv(data_path+'FOD_input_records_'+datetime.today().strftime('%Y-%m-%d')+'_FENZDOC.csv')
FENZ_DOC_polygons.to_file(data_path+'/FOD_input_records_'+datetime.today().strftime('%Y-%m-%d'), layer = "FENZDOC_input_polygons", driver='ESRI Shapefile')



###Read in Scion files ###
###May be multiple files, read in and plot and check data ###
###Should be in CRS NZTM. If not put into this crs###
scion_fires = pd.read_csv(data_path+'Scion_data.csv' )
scion_fires = scion_fires[scion_fires['Source']=='Scion']

###For each file check data and column names and pull out columns we want###
#print(scion_fires.columns.values)
#print(scion_fires.iloc[1,:].to_string())
file1_data = scion_fires[['X','Y','FireDay','FireMth ','FireYr ','Ha ','MapConfid']]
file1_data = file1_data.dropna(subset=['FireDay','FireMth ','FireYr ', 'Ha '])
file1_data = file1_data.rename(columns={'X':'XCoord','Y':'YCoord','Ha ':'VegBurnAreaha', \
                                        'FireDay':'Day','FireMth ':'Month','FireYr ':'Year'})

file1_data['Day'] = pd.to_datetime(file1_data['Day'], format = '%d').dt.day
file1_data['Month'] = pd.to_datetime(file1_data['Month'], format = '%m').dt.month
file1_data['Year'] = pd.to_datetime(file1_data['Year'], format = '%Y').dt.year

###Create geodatframe of points###
geometry = [Point(xy) for xy in zip(file1_data.XCoord, file1_data.YCoord)]
scion = gpd.GeoDataFrame(file1_data, crs="EPSG:2193", geometry=geometry)

### check for duplicate fires (same location and date) ###
scion.drop_duplicates(subset=['XCoord','YCoord', 'Day','Month','Year'], inplace=True)

###Add other required columns###
scion['Source'] = 'Scion'
scion['Hour'] = np.nan
scion['Minute'] = np.nan
scion.loc[scion['Month']>=7,'fy'] = (scion[scion['Month']>=7]['Year']).astype(str) +'/'+ (scion[scion['Month']>=7]['Year']+1).astype(str)
scion.loc[scion['Month']<7,'fy'] = (scion[scion['Month']<7]['Year']-1).astype(str) +'/'+ (scion[scion['Month']<7]['Year']).astype(str)
scion['CADNumber'] = np.nan
scion['HeatSource'] = np.nan
scion['fbVegDesc'] = np.nan
scion['CADoverlap'] = np.nan
scion['polyID'] = np.nan


FENZ_reg = gpd.read_file('FENZ_Regions',layer = 'FENZ_Regions')
FENZ_reg.to_crs(crs="+proj=tmerc +lat_0=0.0 +lon_0=173.0 +k=0.9996 +x_0=1600000.0 +y_0=10000000.0 +datum=WGS84 +units=m ")
FENZ_reg = FENZ_reg[['NRFA_Regio', 'geometry']]
scion = gpd.sjoin(scion, FENZ_reg, how='left')
scion = scion.drop('index_right', axis = 1)
scion = scion.rename(columns={'NRFA_Regio':'FENZDistrictName'})
scion = scion.dropna(subset = 'FENZDistrictName')

scion = scion.reset_index()
scion = scion.drop('index', axis = 1)

###remove fires with location outside NZ boundary according to FENZ regions map (plus buffer) ###
limits = FENZ_reg.total_bounds
scion = scion[(scion['XCoord']>limits[0]-100000)&(scion['XCoord']<limits[2]+100000)&(scion['YCoord']>limits[1]-100000)&(scion['YCoord']<limits[3]+100000)]


### Check if scion points are already in FENZ_DOC points ###
### Want to look for any fires in the same region and occuring on the same date (or within two days) ###
### Want to also check that the size category is the same ###

###Add size category to both scion and FENZ_DOC to compare###
FENZ_DOC.loc[(FENZ_DOC['VegBurnAreaha']>=0) & (FENZ_DOC['VegBurnAreaha']<1),'Area_cat'] = 1
FENZ_DOC.loc[(FENZ_DOC['VegBurnAreaha']>=1) & (FENZ_DOC['VegBurnAreaha']<5),'Area_cat'] = 2
FENZ_DOC.loc[(FENZ_DOC['VegBurnAreaha']>=5) & (FENZ_DOC['VegBurnAreaha']<10),'Area_cat'] = 3
FENZ_DOC.loc[(FENZ_DOC['VegBurnAreaha']>=10) & (FENZ_DOC['VegBurnAreaha']<50),'Area_cat'] = 4
FENZ_DOC.loc[(FENZ_DOC['VegBurnAreaha']>=50) & (FENZ_DOC['VegBurnAreaha']<100),'Area_cat'] = 5
FENZ_DOC.loc[(FENZ_DOC['VegBurnAreaha']>=100),'Area_cat'] = 6

scion['VegBurnAreaha'] = scion['VegBurnAreaha'].astype(float)
scion.loc[(scion['VegBurnAreaha']>=0) & (scion['VegBurnAreaha']<1),'Area_cat'] = 1
scion.loc[(scion['VegBurnAreaha']>=1) & (scion['VegBurnAreaha']<5),'Area_cat'] = 2
scion.loc[(scion['VegBurnAreaha']>=5) & (scion['VegBurnAreaha']<10),'Area_cat'] = 3
scion.loc[(scion['VegBurnAreaha']>=10) & (scion['VegBurnAreaha']<50),'Area_cat'] = 4
scion.loc[(scion['VegBurnAreaha']>=50) & (scion['VegBurnAreaha']<100),'Area_cat'] = 5
scion.loc[(scion['VegBurnAreaha']>=100),'Area_cat'] = 6

###Make a new dataframe with all the scion rows for which there are no records in the FENZ_DOC input with the same date, region and size category###
scion_new = []
for index, row in scion.iterrows():
    scion_overlap = np.where((FENZ_DOC['FENZDistrictName']==row['FENZDistrictName']) & (FENZ_DOC['Day']>row['Day']-1) & (FENZ_DOC['Day']<row['Day']+1)  & (FENZ_DOC['Month']==row['Month']) & (FENZ_DOC['Year']==row['Year'])& (FENZ_DOC['Area_cat']==row['Area_cat']))

    if np.shape(scion_overlap)[1] == 0:
        scion_new.append(dict(row))

scion_new = pd.DataFrame(scion_new)

# scion_new_geo = gpd.GeoDataFrame(scion_new, crs="EPSG:2193")
# fig = plt.figure()
# ax = fig.add_subplot()
# FENZ_reg.plot(ax = ax, color = 'green')
# scion_new_geo.iloc[0:2,:].plot(ax = ax, color = 'm', markersize=8)


scion_new = scion_new[['CADNumber', 'XCoord', 'YCoord', 'Day', 'Month', 'Year', 'Hour', 'Minute', 'fy', 'VegBurnAreaha', 'HeatSource', 'FENZDistrictName', 'Source', 'fbVegDesc', 'MapConfid', 'CADoverlap', 'geometry', 'polyID']]
FENZ_DOC = FENZ_DOC[['CADNumber', 'XCoord', 'YCoord', 'Date', 'Day', 'Month', 'Year', 'Hour', 'Minute', 'fy', 'VegBurnAreaha', 'HeatSource', 'FENZDistrictName', 'Source', 'fbVegDesc', 'MapConfid', 'CADoverlap', 'geometry', 'polyID']]

###Merge the FENZ_DOC data with the new scion records ###
FENZ_DOC_scion = pd.concat([FENZ_DOC, scion_new])

###If FENZ, DOC and scion are the only data being added to the FOD then save and use files at this step ###
### Since the Scion data is point only there is no need to create a polygon file ###
FENZ_DOC_scion_csv = FENZ_DOC_scion.drop('geometry', axis=1)

print('Save FENZ, DOC & Scion records to:'+ data_path+'FOD_input_records_'+datetime.today().strftime('%Y-%m-%d')+'_FENZDOCScion.csv')
FENZ_DOC_scion_csv.to_csv(data_path+'FOD_input_records_'+datetime.today().strftime('%Y-%m-%d')+'_FENZDOCscion.csv')





















