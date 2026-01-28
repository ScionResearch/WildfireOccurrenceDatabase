from datetime import datetime, timedelta
import pytz
import geopandas as gpd
from osgeo import ogr
from osgeo import osr
from math import radians, sin, cos, sqrt, atan2
import csv
import json
import pandas as pd
import logging

class Util:
    
    def __init__(self):
        '''
        init
        '''
        self.pst = pytz.timezone("NZ") # init a time zone object
        self.datetime_format_without_tz = "%Y-%m-%dT%H:%M:%S"

    
    ########### These functions are about datetime processing ###############
    def get_time_zone_value_by_datetime_str(self, datetime_str_without_tz):
        '''
        get time zone by datetime str
        the value of time zone = 12 or 13
        '''
        datetime_obj_without_tz = datetime.strptime(datetime_str_without_tz, self.datetime_format_without_tz) # without timezone
        # get time zone. +12 or +13
        delta = self.pst.localize(datetime_obj_without_tz).dst()
        seconds = delta.total_seconds()
        time_zone_value = 12 + int(seconds/3600)
        return time_zone_value
    
    
    def get_time_zone_value_by_datetime_obj(self, datetime_obj_without_tz):
        '''
        get time zone by datetime obj
        the value of time zone = 12 or 13
        '''
        # get time zone. +12 or +13
        delta = self.pst.localize(datetime_obj_without_tz).dst()
        seconds = delta.total_seconds()
        time_zone_value = 12 + int(seconds/3600)
        return time_zone_value
    
    
    def get_formated_datetime_with_tz_by_datetime_str(self, datetime_str_without_tz):
        ''' 
        @Param datetime_str_without_tz: a datetime str following the format of "%Y-%m-%dT%H:%M:%S"
        Return a datetime object with timezone, like "%Y-%m-%dT%H:%M:%S+12:00" or "%Y-%m-%dT%H:%M:%S+13:00"
        '''
        time_zone_value = self.get_time_zone_value_by_datetime_str(datetime_str_without_tz)
        datetime_str_with_tz = f'{datetime_str_without_tz}+{time_zone_value}:00'
        return datetime.fromisoformat(datetime_str_with_tz)
    
    
    def get_formated_datetime_with_tz_by_datetime_obj(self, datetime_obj_without_tz):
        ''' 
        @Param datetime_obj_without_tz: a datetime obj following the format of "%Y-%m-%dT%H:%M:%S"
        Return a datetime object with timezone, like "%Y-%m-%dT%H:%M:%S+12:00" or "%Y-%m-%dT%H:%M:%S+13:00"
        '''
        time_zone_value = self.get_time_zone_value_by_datetime_obj(datetime_obj_without_tz)
        datetime_str_without_tz = datetime_obj_without_tz.strftime(self.datetime_format_without_tz)
        datetime_str_with_tz = f'{datetime_str_without_tz}+{time_zone_value}:00'
        return datetime.fromisoformat(datetime_str_with_tz)
    
    
    def get_datetime_of_this_hour(self, initial_datetime_with_tz):
        '''
        remove the minutes
        e.g., '2023-07-30T21:15:00+13:00' -> '2023-07-30T21:00:00+13:00'
        return a datetime object
        '''
        # change minute with 00
        new_datetime_object = initial_datetime_with_tz.replace(minute=0)
        
        return new_datetime_object
    
    
    def get_noon_of_day_deprecated(self, initial_datetime_with_tz):
        '''
        get hours=12
        e.g., '2023-07-30T21:15:00+13:00' -> '2023-07-30T12:00:00+13:00'
        '''
        noon_of_day = initial_datetime_with_tz.replace(hour=12, minute=0, second=0)
        return noon_of_day
    
    
    def get_n_hours_before_the_datetime(self, initial_datetime_with_tz, n):
        '''
        e.g., '2023-07-30T23:15:00+13:00' -> '2023-07-30T15:15:00+13:00' when n=8
        '''
        return initial_datetime_with_tz - timedelta(hours=n)
    
    
    def get_n_hours_after_the_datetime(self, initial_datetime_with_tz, n):
        '''
        e.g., '2023-07-30T05:15:00+13:00' -> '2023-07-30T13:15:00+13:00' when n=8
        '''
        return initial_datetime_with_tz + timedelta(hours=n)
    
    
    def get_datetime_by_year_month_day_hour_minute(self, year, month, day, hour_and_minute):
        '''
        get specific datetime
        Note: we do not care seconds
        
        @param year: int. e.g., 2015
        @param month: int. e.g., 12
        @param day: int. e.g., 24
        @param hour_and_minute: str. e.g., 2316 or 0007
        '''
        #print(hour_and_minute[0:1], hour_and_minute[0:1].isdigit())
        if not hour_and_minute[0:1].isdigit():# because the 'time' column in future data may be missing, so treat it as 12:00 local time as sugested
            hour = 12
            minute = 0
        else:
            hour_and_minute = str(hour_and_minute)    
            if len(hour_and_minute) == 5: # e.g., 2316 (23:16)
                hour = int(hour_and_minute[:2])
                minute = int(hour_and_minute[3:])
            else: # if value exists, then its length must be 5. otherwise it is an error
                return None
        
        specific_datetime = datetime(int(year), int(month), int(day), hour, minute, 0)

        # return
        datetime_with_tz = self.get_formated_datetime_with_tz_by_datetime_obj(specific_datetime)
        timezone_hour = self.get_time_zone_value_by_datetime_obj(specific_datetime)
        return (datetime_with_tz,timezone_hour)
    
    
    def get_date_at_end_of_season(self, year, month):
        '''
        @Param year: 1995, int
        @Param month: 3, int
        Return: '199503'
        '''
        if month in [1,2]:
            end_month_of_season = '02'
        elif month in [3,4,5]:
            end_month_of_season = '05'
        elif month in [6,7,8]:
            end_month_of_season = '08'
        elif month in [9,10,11]:
            end_month_of_season = '11'
        elif month in [12]:
            year += 1
            end_month_of_season = '02'
        return f'{year}{end_month_of_season}'
        
        
    ########### These functions are about shapefile ###################
    
    def convert_wgs84_to_nzgd2000(self, lat, long):
        '''
        convert from wgs84 (lat and long) to nzgd2000 (easting and northing)
        '''
        # Coordinate Reference System (CRS)
        SourceEPSG = 4326 # wgs84
        TargetEPSG = 2193 # nzgd2000
        
        # set source and target
        source = osr.SpatialReference()
        source.ImportFromEPSG(SourceEPSG)
        source.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        target = osr.SpatialReference()
        target.ImportFromEPSG(TargetEPSG)
        target.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        
        # transform
        transform = osr.CoordinateTransformation(source, target)
        point = ogr.Geometry(ogr.wkbPoint)
        point.SetPoint_2D(0, float(long), float(lat))
        point.Transform(transform)
        easting = point.GetX()
        northing = point.GetY()
        
        return (easting, northing)
    
    
    def convert_nzgd2000_to_wgs84(self, easting, northing):
        '''
        convert from nzgd2000 (easting and northing) to wgs84 (lat and long)
        '''
        # Coordinate Reference System (CRS)
        SourceEPSG = 2193 # nzgd2000
        TargetEPSG = 4326 # wgs84
        
        # set source and target
        source = osr.SpatialReference()
        source.ImportFromEPSG(SourceEPSG)
        source.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        target = osr.SpatialReference()
        target.ImportFromEPSG(TargetEPSG)
        target.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        
        # transform
        transform = osr.CoordinateTransformation(source, target)
        point = ogr.Geometry(ogr.wkbPoint)
        point.SetPoint_2D(0, float(easting), float(northing))
        point.Transform(transform)
        long = point.GetX()
        lat = point.GetY()
        
        return (lat, long)
    
    
    def get_haversine_distance(self, point1, point2):
        '''
        calculate distance between two points in WGS84
        @Param point1: e.g., (-36.9388394478608, 174.808247317642)
        return distance (unit: km)
        '''
        lat1, long1 = point1
        lat2, long2 = point2
        # Convert degrees to radians
        long1, lat1, long2, lat2 = map(radians, [long1, lat1, long2, lat2])
    
        # use Haversine to calculate distance
        distance_long = long2 - long1
        distance_lat = lat2 - lat1
        a = sin(distance_lat / 2)**2 + cos(lat1) * cos(lat2) * sin(distance_long / 2)**2
        c = 2 * atan2(sqrt(a), sqrt(1 - a))
        distance = 6371 * c  # The radius of the earth is 6371 km
        
        return distance
        
    ############ These functions are about saving and operating files ###############
    
    def save_list_to_csv(self, csv_file_path, data):
        '''
        save list as a csv file.
        @Param data: e.g., [{'ID':'a123','name':'Tom',}, {}, {}]
        '''
        field_name_list = list(data[0].keys())
        
        with open(csv_file_path, 'w', newline='') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=field_name_list)
            print(writer)
            # write header
            writer.writeheader()
    
            # write data
            for row in data:
                print(row)
                writer.writerow(row)
    
    
    def save_dict_to_json(self, json_file_path, data):
        '''
        save dict as a json file
        @Param data: e.g., {'ID':'a123','name':'Tom','gender':'male'}
        '''
        json_data = json.dumps(data)

        with open(json_file_path, 'w') as json_file:
            json_file.write(json_data)

        
    ############ These functions are about OS files ###############
    def get_file_full_path_info(self, file_full_path):
        '''
        @Param file_full_path: e.g., ../Log/calculate_metric.log
        '''

        dir_index = file_full_path.rfind("/")
        file_dir_path = file_full_path[:dir_index] # e.g., ../Log

        file_name = file_full_path[dir_index+1:] # e.g., calculate_metric.log

        dot_index = file_name.rfind(".")
        file_name_without_ext = file_name[:dot_index] # e.g., calculate_metric

        file_extension = file_name[dot_index+1:] # e.g., log

        return (file_dir_path, file_name, file_name_without_ext, file_extension)
