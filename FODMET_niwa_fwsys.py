import requests
import time
from datetime import datetime, timedelta
import pandas as pd
import geopandas as gpd
from osgeo import ogr
import logging
import json
import os
import numpy as np

class FWSYS:
    
    def __init__(self, settings, util):
        self.util = util
        self.init_config(settings)
        self.get_headers()
        self.init_file()
        self.init_eId_to_locationId_and_stationName()
        self.init_landcovertype_to_fuelclass()
        self.init_closest_weather_zone_station()
        self.init_SOI_and_ENSO()
        
    ################# init start #####################
    
    def init_config(self, settings):
        '''
        these variables are stored in config.ini
        '''
        # credentials
        self.fwsys_url = settings.get('API Credentials', 'fwsys_url')
        self.fwsys_username = settings.get('API Credentials', 'fwsys_username')
        self.fwsys_password = settings.get('API Credentials', 'fwsys_password')
        # weather zone station
        self.weather_zone_shapefile_path = settings.get('Data', 'weather_shapefile_path')
        # weather station neighbours
        self.weather_station_neighbours_path = settings.get('Data', 'weather_station_neighbours_path')
        self.maximum_weather_zone_station_distance = int(settings.get('Data', 'maximum_weather_zone_station_distance'))
        # landcover to fuelclass
        self.landconver_to_fuelclass_path = settings.get('Data', 'fuel_file_path')
        self.landconver_to_fuelclass_sheet_name = settings.get('Data', 'fuel_sheet_name')
        # SOI and ENSO
        self.soi_file_path = settings.get('Data', 'soi_file_path')
        # RUN
        self.number_of_api_per_second = int(settings.get('RUN', 'number_of_api_per_second'))
        self.time_consumption_of_one_api = float(settings.get('RUN', 'time_consumption_of_one_api'))
        
    def get_headers(self):
        ''' get token '''
        response = requests.post(f'{self.fwsys_url}/tokens', data={'username': self.fwsys_username, 'password': self.fwsys_password}, timeout=5)
        
        if response.status_code != 200:
            error_message = f'[ERROR] get_headers() has a bug. status_code != 200. status_code = {response.status_code}.'
            logging.error(error_message)
            print(error_message)
            
        token = response.json()
        
        self.headers = {'Authorization': f'Bearer {token["accessToken"]}'}
        
        
    def init_file(self):
        '''
        file path
        '''
        # open weather zone station shapefile
        self.weather_zone_shapefile = ogr.Open(self.weather_zone_shapefile_path)
        # read weather zone stations
        weather_zone_stations_all_df = gpd.read_file(self.weather_zone_shapefile_path)
        self.weather_zone_stations_df = weather_zone_stations_all_df[['NIWA_Stati', 'Easting', 'Northing']]
        
        
    def init_eId_to_locationId_and_stationName(self):
        '''
        We get eId from weather zone station shapefile, then we need to get corresponding location id and station name for further use
        return two maps. eId->location id, eId->station name
        '''
        # init two mappings
        self.eId_to_locationId = {}
        self.eId_to_stationName = {}
        
        # retrieve data
        location_list = self.get_locations()
        # process data
        for i in location_list:
            if 'eId' not in i:
                continue
            eId = i['eId']
            
            # location id
            if 'lId' in i:
                location_id = i['lId']
            else:
                location_id = None
            self.eId_to_locationId[eId] = location_id
            
            # station name
            if 'name' in i:
                station_name = i['name']
            else:
                station_name = None
            self.eId_to_stationName[eId] = station_name
        
    
    def init_landcovertype_to_fuelclass(self):
        '''
        generate landcovertype -> fuelclass maping
        '''
        # get mapping data
        data = pd.read_excel(self.landconver_to_fuelclass_path, sheet_name=self.landconver_to_fuelclass_sheet_name)

        # convert it into a dict
        landcovertype_to_fuelclass = {}
        for index, row in data.iterrows():
            landcover_type = row['land_cover_type']
            fuel_type = row['fuel_type']
            landcovertype_to_fuelclass[landcover_type] = fuel_type

        self.landcovertype_to_fuelclass = landcovertype_to_fuelclass
    
    
    def init_closest_weather_zone_station(self):
        '''
        read json file and convert it to dict
        the json file stores closest weather zone station.
        return dict
        '''
        if os.path.exists(self.weather_station_neighbours_path):
            with open(self.weather_station_neighbours_path, 'r') as json_file:
                self.weather_station_neighbour_dict = json.load(json_file)
    
    def init_SOI_and_ENSO(self):
        '''
        init SOI and ENSO
        '''
        # step 1: init SOI
        self.soi_monthly_df = pd.read_csv('../Data/FODMET/soi_monthly.csv', dtype={'date': str})
        self.soi_monthly_df.set_index('date', inplace=True)

        # step 2: init ENSO
        # calculate five-month rolling average
        rolling_average_df = self.soi_monthly_df['SOI'].rolling(window=5).mean()
        rolling_average_df = rolling_average_df.to_frame(name='5month_rolling_average')
        rolling_average_df.dropna(inplace=True) # remove NaN
        # filter months in 02 (Summer), 05 (Autumn), 08 (Winter), 11 (Spring)
        enso_df = rolling_average_df[rolling_average_df.index.str[-2:].isin(['02', '05', '08', '11'])]
        self.enso_df = enso_df.copy()
        self.enso_df.loc[:, 'enso'] = None
        # determine enso type
        for index, row in self.enso_df.iterrows():
            if row['5month_rolling_average'] < -7:
                enso = 'El Nino'
            elif row['5month_rolling_average'] > 7:
                enso = 'La Nina'
            else:
                enso = 'Neutral'
            self.enso_df.loc[index, 'enso'] = enso
        
    ################################ init end ############################3#########    
      
    
    
    
    ################# utils to deal with weather stations start #####################
    def get_locations(self):
        '''
        call the API /locations and get all related information
        '''
        response = requests.get(f'{self.fwsys_url}/locations', headers=self.headers, timeout=5)
        
        if response.status_code != 200:
            error_message = f'[ERROR] get_locations() has a bug. status_code != 200. status_code = {response.status_code}.'
            logging.error(error_message)
            print(error_message)
            
        locations = response.json()
        return locations
    
    
    def get_full_weather_zone_stations(self):
        '''
        There are 479 weather stations via API. There are only 324 weather stations in FENZ weather zone shapefile. 
        Some weather stations exist in API but not in shapefile, so we need to get full weather zone stations.
        Return 
        '''
        #### step 1: get API station list
        API_station_list = self.get_locations()
        # remove those that are not active, no long/lat
        filtered_API_station_list = []
        for i in API_station_list:
            if ('latitude' not in i) or ('longitude' not in i) or (i['isActive']==False):
                pass
            else:
                filtered_API_station_list.append(i)
                
        API_station_df = pd.DataFrame()
        for i in filtered_API_station_list:
            (easting, northing) = self.util.convert_wgs84_to_nzgd2000(i['latitude'], i['longitude'])
            new_row = {'NIWA_Stati': i['eId'], 'Easting': easting, 'Northing': northing}
            API_station_df = pd.concat([API_station_df, pd.DataFrame([new_row])], ignore_index=True)
        
        ####### step 2: get FENZ weather zone shapefile list
        # read weather zone station shapefile
        fenz_shp_station_df = gpd.read_file(self.weather_zone_shapefile_path)
        # only keep important columns
        fenz_shp_station_df = fenz_shp_station_df.loc[:, ['NIWA_Stati','Easting','Northing']]
        
        # get a dataframe that exist in api but not exist in FENZ shp file
        api_yes_shp_no_df = API_station_df[~API_station_df['NIWA_Stati'].isin(fenz_shp_station_df['NIWA_Stati'])]
        
        # concat 2 dataframes
        full_df = pd.concat([fenz_shp_station_df, api_yes_shp_no_df], axis=0, ignore_index=True)
        return full_df
        
        
    def get_weather_station_neighbours(self):
        '''
        When we get no data in its own station, we need to find the closest weather stations. We hope each wildfire has weather data.
        For Nearest weather station, this is purely based on distance and can be stations that's not in the FENZ weather zone station list
        
        Return a dict in which key is NIWA_Stati, value is a list in which each element is a NIWA_Stati
        '''
        station_dict = {}
        
        weather_zone_location_df = self.get_full_weather_zone_stations()
        
        # get cartesian product
        cartesian_product_df = weather_zone_location_df.assign(key=1).merge(weather_zone_location_df.assign(key=1), on='key').drop('key', axis=1)
        
        # remove duplicate lines
        cartesian_product_df = cartesian_product_df[cartesian_product_df['NIWA_Stati_x'] != cartesian_product_df['NIWA_Stati_y']]

        # reset index
        cartesian_product_df = cartesian_product_df.reset_index(drop=True)
        # print(f'get_closest_weather_stations(), cartesian_product_df')
        # print(cartesian_product_df)
        
        # define a df that store the observations that within 30km
        closest_df = pd.DataFrame(columns=['NIWA_Station_1', 'NIWA_Station_2', 'Distance'])
        data_count = cartesian_product_df.shape[0]
        # loop weather zone stations
        for index, row in cartesian_product_df.iterrows():
            log_info = f'[INFO] processing {index+1}/{data_count} ({int((index+1)*100/data_count)}%).'
            logging.info(log_info)
            print(log_info)
            
            point1 = self.util.convert_nzgd2000_to_wgs84(row['Easting_x'], row['Northing_x'])
            point2 = self.util.convert_nzgd2000_to_wgs84(row['Easting_y'], row['Northing_y'])
            distance_between_them = int(self.util.get_haversine_distance(point1, point2))
            # determine
            if distance_between_them <= self.maximum_weather_zone_station_distance: # ok
                new_row_data = {'NIWA_Station_1': row['NIWA_Stati_x'], 'NIWA_Station_2': row['NIWA_Stati_y'], 'Distance': distance_between_them}
                closest_df.loc[len(closest_df)] = new_row_data
            else: # not ok
                pass
        
        # generate dict
        # firstly, sort them by distance ascent
        df_sorted = closest_df.sort_values(by=['NIWA_Station_1', 'Distance'])
        # secondly, generate dict
        for index, row in df_sorted.iterrows():
            if row['NIWA_Station_1'] not in station_dict:
                station_dict[row['NIWA_Station_1']] = [row['NIWA_Station_2']]
            else:
                station_dict[row['NIWA_Station_1']].append(row['NIWA_Station_2'])
        
        return station_dict
    
    def get_closest_weather_station_in_shapefile(self, lat, long):
        '''
        There are several gaps in FENZ weather station shapefiles. 
        If a fire just locates in the gap, then assign a nearest weather station for this fire. 
        The weather station is in shapefile.
        
        return NIWA_Stati (ie. eId)
        '''
        nearest_index = -1
        nearest_distance = float('inf')
        
        # loop the weather zone dataframe
        for index, row in self.weather_zone_stations_df.iterrows():
            current_distance = self.util.get_haversine_distance((lat, long), self.util.convert_nzgd2000_to_wgs84(row['Easting'], row['Northing']))
            if current_distance < nearest_distance:
                nearest_distance = current_distance
                nearest_index = index
        
        return self.weather_zone_stations_df.loc[nearest_index, :]['NIWA_Stati']
    
    def get_weather_zone_station_all_info(self, lat, long):
        '''
        loop in FENZ weather zone shapefile, to determine which zone a fire belongs to
        '''
        # init
        location_id = None
        station_name = None
        niwa_station = None
        
        # convert from lat & long to nzgd2000
        easting, northing = self.util.convert_wgs84_to_nzgd2000(lat, long)
        # print(f'easting={easting}, northing={northing}')

        # define the point you want to check
        centroid_pt = ogr.Geometry(ogr.wkbPoint)
        centroid_pt.AddPoint(easting, northing)

        # search whether within polygon
        lyr = self.weather_zone_shapefile.GetLayer()
        
        # determine whether this coordinate is in the weather zone shapefile
        weather_zone = None
        for zone in lyr:
            geom = zone.GetGeometryRef()
            if geom.Contains(centroid_pt):
                weather_zone = zone
                break

        # get station details
        if weather_zone: # withinweatherzonestation
            niwa_station = weather_zone.GetFieldAsString('NIWA_Stati')
            niwa_zone = weather_zone.GetFieldAsString('NRFA_Name')
        else: # find the nearest one
            niwa_station = self.get_closest_weather_station_in_shapefile(lat, long)
            niwa_zone = "-9999"
        # get location_id
        if niwa_station in self.eId_to_locationId:
            location_id = self.eId_to_locationId[niwa_station]

        if niwa_station in self.eId_to_stationName:
            station_name = self.eId_to_stationName[niwa_station]
            
        return (location_id, station_name, niwa_station, niwa_zone)
    ################# utils to deal with weather stations end #####################
    
    

    ################# utils to calculate weather metrics start #####################
    
    def retrieve_observations(self, location_id, product_type, from_datetime, end_datetime, external_product_id):
        ''' 
        retrieve observation results via API 
        This function is called when we get specific weather metric
        '''
        # control API flow
        sleep_time = (1-self.number_of_api_per_second*self.time_consumption_of_one_api)/self.number_of_api_per_second
        if sleep_time >0:
            time.sleep(sleep_time)
        
        # print(f'retrieve_observations(), location_id={location_id}, product_type={product_type}, from={from_datetime}, end={end_datetime}, external={external_product_id}')
        # make sure the dateime is iso format
        from_datetime = from_datetime.isoformat()
        end_datetime = end_datetime.isoformat()
        
        # call the API
        
        response = requests.get(f'{self.fwsys_url}/locations/{location_id}/observations', 
                                headers = self.headers,
                                params={'startDate': from_datetime, 'endDate': end_datetime, 
                                        'productType': product_type}, 
                                timeout=5)
        
        # if fail to call the API (except the token reason), then terminate the program
        if response.status_code != 200:
            error_message = f'[ERROR] retrieve_observations() has a bug. status_code != 200. status_code = {response.status_code}.'
            logging.error(error_message)
            print(error_message)
        
        # parse the result
        jsondata = response.json()
        
        # if token is expired, then get token again. The format of the error is: {'code': 'INVALID-TOKEN', 'message': 'INVALID TOKEN', 'additionalMessage': ''}
        if ('code' in jsondata) and (jsondata['code'] == 'EXPIRED-TOKEN'):
            log_info = '[INFO] token expired. Getting another token.'
            logging.debug(log_info)
            self.get_headers() # get token again
            response = requests.get(f'{self.fwsys_url}/locations/{location_id}/observations', 
                                    headers = self.headers,
                                    params={'startDate': from_datetime, 'endDate': end_datetime, 
                                            'productType': product_type}, 
                                    timeout=5)
            
            # if fail to call the API (except the token reason), then terminate the program
            if response.status_code != 200:
                error_message = f'[ERROR] retrieve_observations() has a bug. status_code != 200. status_code = {response.status_code}.'
                logging.error(error_message)
                print(error_message)
            
            jsondata = response.json()
        
        if external_product_id:
            jsondata = [p for p in jsondata if p.get('externalProductId', '').startswith(external_product_id)]
        # print('retrieve_observations(), jsondata is: ', jsondata)
        
        # if there is no data returned from the API
        if (len(jsondata) == 0) or ('timeseries' not in jsondata[0]):
            return []
        
        # extract data from the key: timeseries. It is an 1-d array with many elements.
        data = []
        for v in jsondata[0]['timeseries']:
            tmp_dict = {}
            # handle date
            datetime_str_without_tz = v['validityTime'].replace('Z', '')
            time_zone_value = self.util.get_time_zone_value_by_datetime_str(datetime_str_without_tz)
            datetime_str_with_tz = f'{datetime_str_without_tz}+{time_zone_value}:00'
            tmp_dict['date'] = datetime.fromisoformat(datetime_str_with_tz) + timedelta(hours=time_zone_value)
            # handle value
            tmp_dict['value'] = v['value']
            # add the dict to list
            data.append(tmp_dict)
        
        return data
        
        
    def get_decaminutely_weather_metrics_1(self, location_id, product_type, fire_datetime, timezone_hour, external_product_id, metric_group_name, keys, n):
        '''
        As several decaminutely updated metrics have the same calculation method, a common function is defined here.
        One metric has 8 metrics, like air_temperature, relative_humidity, wind_speed
        '''
        # initiate metric value
        the_metric = metric_noon = metric_max_8b = metric_min_8b = metric_avg_8b = metric_max_8a = metric_min_8a = metric_avg_8a = -9999
        
        # remove the minutes.
        fire_datetime_of_this_hour = self.util.get_datetime_of_this_hour(fire_datetime) 
        # calculate start date and end date for the API
        fire_datetime_start = self.util.get_n_hours_before_the_datetime(fire_datetime_of_this_hour, n)
        fire_datetime_end = self.util.get_n_hours_after_the_datetime(fire_datetime_of_this_hour, n)
        # print(f'get_decaminutely_weather_metrics_1() fire_datetime is {fire_datetime}. from={fire_datetime_start}, end={fire_datetime_end}')
        
        # get data via API
        
        data_all = self.retrieve_observations(location_id, product_type, fire_datetime_start, fire_datetime_end, external_product_id)
        # print(f'get_decaminutely_weather_metrics_1() data_all is: {data_all}')
        
        if len(data_all) == 0:# if no data is found
            log_info = f'[WARNING] {metric_group_name} got no data.'
            logging.debug(log_info)
        else: # if data is found
            data_hourly = [d for d in data_all if d['date'].minute == 0]
            # print(f'get_decaminutely_weather_metrics_1() data_hourly is {data_hourly}')
            
            if len(data_hourly) == 0: # all data is missing. It is less likely to happen
                log_info = f'[WARNING] {metric_group_name} got some data, but no hourly data'
                logging.debug(log_info)
            elif len(data_hourly) == n*2+1: # no missing value
                # handle the_metric
                the_metric = data_hourly[n]['value']
                # handle the metrics 8 hours before the start of the fire
                data_n_hours_before_dict = data_hourly[:n]
                data_n_hours_before = [i['value'] for i in data_n_hours_before_dict]
                metric_max_8b = max(data_n_hours_before)
                metric_min_8b = min(data_n_hours_before)
                metric_avg_8b = sum(data_n_hours_before)/n
                # handle the metrics 8 hours after the start of the fire
                data_n_hours_after_dict = data_hourly[n+1:]
                data_n_hours_after = [i['value'] for i in data_n_hours_after_dict]

                metric_max_8a = max(data_n_hours_after)
                metric_min_8a = min(data_n_hours_after)
                metric_avg_8a = sum(data_n_hours_after)/n
            else: # part data is missing
                # handle the_metric
                the_metric_index = -1
                for i in range(len(data_hourly)):
                    if data_hourly[i]['date'] == fire_datetime_of_this_hour:
                        the_metric_index = i
                        the_metric = data_hourly[i]['value']
                    
                if the_metric_index == -1:
                    log_info = f'[WARNING] {metric_group_name} got very limited data that is impossible to calculate metrics.'
                    logging.debug(log_info)
                elif the_metric_index == n: # before n hours is ok
                    data_n_hours_before_dict = data_hourly[:n]
                    data_n_hours_before = [i['value'] for i in data_n_hours_before_dict]
                    metric_max_8b = max(data_n_hours_before)
                    metric_min_8b = min(data_n_hours_before)
                    metric_avg_8b = sum(data_n_hours_before)/n
                    log_info = f'[WARNING] {metric_group_name} got some data, just before n hours is ok'
                    logging.debug(log_info)
                else: # maybe after n hours is ok
                    if len(data_hourly)-(the_metric_index+1) == n: # after n hours is ok
                        data_n_hours_after_dict = data_hourly[the_metric_index+1:]
                        data_n_hours_after = [i['value'] for i in data_n_hours_after_dict]
                        metric_max_8a = max(data_n_hours_after)
                        metric_min_8a = min(data_n_hours_after)
                        metric_avg_8a = sum(data_n_hours_after)/n
                        log_info = f'[WARNING] {metric_group_name} got some data, just after n hours is ok'
                        logging.debug(log_info)
                    else:
                        log_info = f'[WARNING] {metric_group_name} just got the_metric data, but no before n hours nor after n hours'
                        logging.debug(log_info)
            
            # handle noon (we hope noon is in the date range)
            for j in data_hourly:
                if j['date'].hour == timezone_hour:
                    metric_noon = j['value']
        
        if metric_noon == -9999: # if not found in existing data, then get it separately
            if timezone_hour==12:
                noon_datetime = fire_datetime.replace(hour=12, minute=0, second=0)
            elif timezone_hour == 13:
                noon_datetime = fire_datetime.replace(hour=13, minute=0, second=0)
            else:
                pass

            data_noon = self.retrieve_observations(location_id, product_type, noon_datetime, noon_datetime, external_product_id)
            if len(data_noon) == 1:
                metric_noon = data_noon[0]['value']
            elif len(data_noon) == 0:
                log_info = '[WARNING] {metric_group_name} has no noon data'
                logging.debug(log_info)
            else:
                error_message = f'[ERROR] The program has a bug when get {metric_group_name} noon data.'
                # metric_noon = data_noon[-1]['value']
                raise RuntimeError(error_message)
        
        # return
        return_data = {keys[0]: the_metric, keys[1]: metric_noon, 
                       keys[2]: metric_max_8b, keys[3]: metric_min_8b,keys[4]: round(metric_avg_8b,2), 
                       keys[5]: metric_max_8a, keys[6]: metric_min_8a, keys[7]: round(metric_avg_8a,2)}
        return return_data
    
    
    def get_decaminutely_weather_metrics_2(self, location_id, product_type, fire_datetime, external_product_id, metric_group_name):
        '''
        As several decaminutely updated metrics have the same calculation method, a common function is defined here.
        One metric has only 1 metric, like wind_direction, soil_moisture, soil_temperature
        '''
        # remove the minutes
        fire_datetime = self.util.get_datetime_of_this_hour(fire_datetime)
        
        # get data via API
        data_all = self.retrieve_observations(location_id, product_type, fire_datetime, fire_datetime, external_product_id)
        
        # no data
        if len(data_all) == 0:
            the_metric = -9999
            log_info = f'[WARNING] {metric_group_name} got no data'
            logging.debug(log_info) 
        elif len(data_all) == 1:
            # calculate the metric: wd
            the_metric = data_all[0]['value']
        else:
            error_message = f'[ERROR] {metric_group_name} has a bug. len(data_all) != 0 or 1. Currently data_all is: {data_all}'
            raise RuntimeError(error_message)
        
        # return
        return the_metric
    
    
    
    def get_hourly_weather_metrics(self, location_id, product_type, fire_datetime, external_product_id, metric_group_name, keys, n):
        '''
        As several hourly updated metrics have the same calculation method, a common function is defined here.
        '''
        # remove the minutes
        fire_datetime_of_this_hour = self.util.get_datetime_of_this_hour(fire_datetime) 
        
        # calculate start date and end date for the API
        fire_datetime_start = self.util.get_n_hours_before_the_datetime(fire_datetime_of_this_hour, n)
        fire_datetime_end = self.util.get_n_hours_after_the_datetime(fire_datetime_of_this_hour, n)
        # print(f'get_hourly_weather_metrics(), fire date is {fire_datetime_of_this_hour}. get data from {fire_datetime_start} to {fire_datetime_end}')
        
        # get data via API
        data_all = self.retrieve_observations(location_id, product_type, fire_datetime_start, fire_datetime_end, external_product_id)
        # print('get_hourly_weather_metrics() data_all', data_all)
        
        # calculate metrics
        the_metric = the_metric_8b = the_metric_8a = -9999
        
        if len(data_all)==0:
            warning_info = f'[WARNING] {metric_group_name} got no data'
            logging.debug(warning_info)
        else:
            for i in data_all:
                if i['date'] == fire_datetime_of_this_hour:
                    the_metric = i['value']
                elif i['date'] == fire_datetime_start:
                    the_metric_8b = i['value']
                elif i['date'] == fire_datetime_end:
                    the_metric_8a = i['value']
                else:
                    pass
            # got data, but not full data
            if the_metric == -9999 or the_metric_8b == -9999 or the_metric_8a == -9999:
                warning_message = f'[WARNING] {metric_group_name} not get full data. Currently the_metric={the_metric}, the_metric_8b={the_metric_8b}, the_metric_8a={the_metric_8a}.'
                logging.debug(warning_message)
            
        # return
        return_data = {keys[0]: the_metric, 
                       keys[1]: the_metric_8b, keys[2]: the_metric_8a}
        return return_data   
    
    
    
    def get_daily_weather_metrics(self, location_id, product_type, fire_datetime, external_product_id, metric_group_name):
        '''
        As several daily updated metrics have the same calculation method, a common function is defined here.
        '''
        
        daily_datetime_start = fire_datetime.replace(hour=12, minute=0, second=0)
        daily_datetime_end = fire_datetime.replace(hour=13, minute=0, second=0)
        # print(f'get_daily_weather_metrics() Fire date is {fire_datetime}. get data from {daily_datetime_start} to {daily_datetime_end}')
        
        # get data via API
        data_all = self.retrieve_observations(location_id, product_type, daily_datetime_start, daily_datetime_end, external_product_id)
        # print('get_daily_weather_metrics() data_all', data_all)
        
        if len(data_all)==0:
            warning_info = f'[WARNING] {metric_group_name} got no data'
            logging.debug(warning_info)
            return -9999
        elif len(data_all) == 1:
            return data_all[0]['value']
        else:
            error_message = f'[ERROR] {metric_group_name} has a bug. len(data_all) != 0 or 1. data_all is: {data_all}'
            raise RuntimeError(error_message)
    
    
    def all_key_metrics_ok(self, location_id, fire_datetime, timezone_hour):
        '''
        If any of the below criterial matches, then use the nearest weather station (return False):
        1) There's no daily FWI value
        2) There's no hourly wind speed or wind speed noon
        3) There's no hourly temperature or temperature noon
        
        Return True or False
        '''
        is_ok = False
        
        # process datetime
        fire_datetime_of_this_hour = self.util.get_datetime_of_this_hour(fire_datetime)
        
        if timezone_hour == 12:
            fire_datetime_noon = fire_datetime.replace(hour=12, minute=0, second=0)
        elif timezone_hour == 13:
            fire_datetime_noon = fire_datetime.replace(hour=13, minute=0, second=0)
        else:
            pass
        
        # step 1: fwi noon
        is_fwi_ok = False
        noon_fwi_data = self.retrieve_observations(location_id, 'daily_fire_weather_index', fire_datetime_noon, fire_datetime_noon, 'obs')
        if len(noon_fwi_data)==1: # if fwi_noon_exists
            # print(f"fwi noon={noon_fwi_data[0]['value']}")
            is_fwi_ok = True
        elif len(noon_fwi_data)==0:
            pass
        else:
            error_message = '[ERROR] API ERROR. len(noon_fwi_data) != 0 or 1.'
            raise RuntimeError(error_message)
        
        # step 2: air temperature noon or air temperature hourly
        if is_fwi_ok:
            noon_air_temp_data = self.retrieve_observations(location_id, 'air_temperature', fire_datetime_noon, fire_datetime_noon, 'CliDB')
            if len(noon_air_temp_data)==1:
                # print(f"temperature noon={noon_air_temp_data[0]['value']}")
                is_ok = True
            elif len(noon_air_temp_data)==0:
                hourly_air_temp_data = self.retrieve_observations(location_id, 'air_temperature', fire_datetime_of_this_hour, fire_datetime_of_this_hour, 'CliDB')
                if len(hourly_air_temp_data)==1:
                    # print(f"temperature hourly={hourly_air_temp_data[0]['value']}")
                    is_ok = True
                elif len(hourly_air_temp_data)==0:
                    pass
                else:
                    error_message = '[ERROR] API ERROR. len(hourly_air_temp_data) != 0 or 1.'
                    raise RuntimeError(error_message)
            else:
                error_message = '[ERROR] API ERROR. len(noon_air_temp_data) != 0 or 1.'
                raise RuntimeError(error_message)
                    
        if not is_ok:
            if not is_fwi_ok:
                log_info = '[INFO] fwi has no data'
            else:
                log_info = '[INFO] fwi has data, but air temperature has no data'
            logging.debug(log_info)
            
        return is_ok
        
        
   ################# utils to calculate weather metrics end #####################     
    
   ################# functions that directly calculate metrics ##################### 
    
    def get_weather_zone_station_metrics(self, station_name, station_id):
        '''
        get weather zone station
        
        1 metrics:
        1) WxName: station name
        2) WxId: station id
        '''
        
        return {'WxName':station_name, 'WxID':int(station_id)}
    
    
    def get_air_temperature_metrics(self, location_id, fire_datetime, n=8):
        ''' 
        FWSYS metric: Observed screen air temperature
        API product type: CliDB air_temperature
        units:'°C'
        
        @param n: n hours before/after the start of the fire
        
        8 metrics:
        1) Temp: Hourly Temp at start time of fire
        2) TempNoon: Temp at noon on day of fire
        3) TempMax8B: Max temperature 8 hours before the start of the fire
        4) TempMin8B: Min temperature 8 hours before the start of the fire
        5) TempAvg8B: Average temperature 8 hours before the start of the fire
        6) TempMax8A: Max temperature 8 hours after the start of the fire
        7) TempMin8A: Min temperature 8 hours after the start of the fire
        8) TempAvg8A: Average temperature 8 hours after the start of the fire
        '''
        metric_group = 'air temperature'
        log_info = f'[INFO] Calculating {metric_group} metrics: 1) Temp, 2) TempNoon, 3) TempMax8B, 4) TempMin8B, 5) TempAvg8B, 6) TempMax8A, 7) TempMin8A, 8) TempAvg8A'
        logging.debug(log_info)

        product_type = 'air_temperature'
        external_product_id = 'CliDB'

        keys = ['Temp','TempNoon','TempMax8B','TempMin8B','TempAvg8B','TempMax8A','TempMin8A','TempAvg8A'] # the order matters    
        _, timezone_hour = self.util.get_datetime_by_year_month_day_hour_minute(fire_datetime.year, fire_datetime.month, fire_datetime.day, '12:00') # 12:00 and 13:00 must be in the same time zone
        
        return self.get_decaminutely_weather_metrics_1(location_id, product_type, fire_datetime, timezone_hour, external_product_id, metric_group, keys, n)
        
        

    def get_relative_humidity_metrics(self, location_id, fire_datetime, n=8):
        ''' 
        FWSYS metric: Observed screen relative humidity
        API product type: CliDB relative_humidity
        units:'%'
        
        @param n: n hours before/after the start of the fire
        
        8 metrics:
        1) RH: Hourly Relative Humidity at start time of fire
        2) RHNoon: Relative Humidity at noon on day of fire
        3) RHMax8B: Max Relative Humidity 8 hours before the start of the fire
        4) RHMin8B: Min Relative Humidity 8 hours before the start of the fire
        5) RHAvg8B: Average Relative Humidity 8 hours before the start of the fire
        6) RHMax8A: Max Relative Humidity 8 hours after the start of the fire
        7) RHMin8A: Min Relative Humidity 8 hours after the start of the fire
        8) RHAvg8A: Average Relative Humidity 8 hours after the start of the fire
        '''
        metric_group = 'relative humidity'
        log_info = f'[INFO] Calculating {metric_group} metrics: 1) RH, 2) RHNoon, 3) RHMax8B, 4) RHMin8B, 5) RHAvg8B, 6) RHMax8A, 7) RHMin8A, 8) RHAvg8A'
        logging.debug(log_info)
        
        product_type = 'relative_humidity'
        external_product_id = 'CliDB'
        
        keys = ['RH','RHNoon','RHMax8B','RHMin8B','RHAvg8B','RHMax8A','RHMin8A','RHAvg8A'] # the order matters
        
        _, timezone_hour = self.util.get_datetime_by_year_month_day_hour_minute(fire_datetime.year, fire_datetime.month, fire_datetime.day, '12:00') # 12:00 and 13:00 must be in the same time zone
        
        return self.get_decaminutely_weather_metrics_1(location_id, product_type, fire_datetime, timezone_hour, external_product_id, metric_group, keys, n)
        
    
    def get_wind_speed_metrics(self, location_id, fire_datetime, n=8):
        ''' 
        FWSYS metric: Observed surface wind speed adjusted to 10m
        API product type: CliDB wind_speed_adj10m
        units: The unit is m/s via API, but I will converted m/s to km/h. The unit in FWSYS is km/h. (1 m/s = 3.6 km/h)
        
        @param n: n hours before/after the start of the fire
        
        8 metrics:
        1) WS: Hourly Wind Speed at start time of fire
        2) WSNoon: Wind Speed at noon on day of fire
        3) WSMax8B: Max Wind Speed 8 hours before the start of the fire
        4) WSMin8B: Min Wind Speed 8 hours before the start of the fire
        5) WSAvg8B: Average Wind Speed 8 hours before the start of the fire
        6) WSMax8A: Max Wind Speed 8 hours after the start of the fire
        7) WSMin8A: Min Wind Speed 8 hours after the start of the fire
        8) WSAvg8A: Average Wind Speed 8 hours after the start of the fire
        '''
        metric_group = 'wind speed'
        log_info = f'[INFO] Calculating {metric_group} metrics: 1) WS, 2) WSNoon, 3) WSMax8B, 4) WSMin8B, 5) WSAvg8B, 6) WSMax8A, 7) WSMin8A, 8) WSAvg8A'
        logging.debug(log_info)
        
        product_type = 'wind_speed_adj10m'  #'wind_speed'   #    ###before 2011 needs to be wind_speed, after 2011 needs to be wind_speed_adj10m
        external_product_id = 'CliDB'
        
        keys = ['WS','WSNoon','WSMax8B','WSMin8B','WSAvg8B','WSMax8A','WSMin8A','WSAvg8A'] # the order matters
        
        _, timezone_hour = self.util.get_datetime_by_year_month_day_hour_minute(fire_datetime.year, fire_datetime.month, fire_datetime.day, '12:00') # 12:00 and 13:00 must be in the same time zone
        
        data = self.get_decaminutely_weather_metrics_1(location_id, product_type, fire_datetime, timezone_hour, external_product_id, metric_group, keys, n)
        
        CONVERT_RATIO = 3.6 # 1 m/s = 3.6 km/h
        for key, value in data.items():
            if value != -9999:
                data[key] = round(value, 2)   ##round(value * CONVERT_RATIO, 2)
        
        return data
        
        
    def get_wind_direction_metrics(self, location_id, fire_datetime):
        '''
        FWSYS metric: Observed surface wind direction (10m)
        API product type: CliDB wind_from_direction
        units:'°T'
        
        1 metrics:
        1) WD: Hourly Wind direction at the start of the fire
        '''
        metric_group = 'wind direction'
        log_info = f'[INFO] Calculating {metric_group} metric: 1) WD'
        logging.debug(log_info)
        
        product_type = 'wind_from_direction'
        external_product_id = 'CliDB'
        
        
        wd = self.get_decaminutely_weather_metrics_2(location_id, product_type, fire_datetime, external_product_id, metric_group)
        return {'WD': wd}
        
    
    def get_soil_moisture_metrics(self, location_id, fire_datetime):
        '''
        Hourly Soil moisture: moisture in the soil, just like relative_humidity is in the air
        units: %
        
        1 metrics:
        1) SoilMoisture: moisture in the soil
        '''
        
        metric_group = 'soil moisture'
        log_info = f'[INFO] Calculating {metric_group} metric: 1) SoilMoisture'
        logging.debug(log_info)
        
        product_type = 'fwsys_soil_moisture'
        external_product_id = 'CliDB-ND'
        
        soil_moisture = self.get_decaminutely_weather_metrics_2(location_id, product_type, fire_datetime, external_product_id, metric_group)
        return {'SoilMoist': soil_moisture}
    
    
    def get_soil_temperature_metrics(self, location_id, fire_datetime):
        '''
        Hourly Soil temperature: temperature in the soil, just like air_temperature is in the air
        units: %
        
        1 metrics:
        1) SoilTemp: temperature in the soil
        '''
        
        metric_group = 'soil temperature'
        log_info = f'[INFO] Calculating {metric_group} metric: 1) SoilTemp'
        logging.debug(log_info)
        
        product_type = 'fwsys_soil_temperature'
        external_product_id = 'CliDB-ND'
        
        soil_temperature = self.get_decaminutely_weather_metrics_2(location_id, product_type, fire_datetime, external_product_id, metric_group)
        return {'SoilTemp': soil_temperature}
        
        
    def get_fine_fuel_moisture_code_metrics(self, location_id, fire_datetime, n=8):
        '''
        FWSYS metric: Observed Fine Fuel Moisture Code
        API product type: obs fire_fine_fuel_moisture_code
        units: -
        
        4 metrics:
        1) FFMCNoon: Fine Fuel Moisture Code at noon on day of fire
        2) FFMC: Fine Fuel Moisture Code at start time of fire
        3) FFMC8B: Fine Fuel Moisture Code 8 hours before the start of the fire
        4) FFMC8A: Fine Fuel Moisture Code 8 hours after the start of the fire
        '''
        metric_group_overall = 'Fine Fuel Moisture Code'
        log_info = f'[INFO] Calculating {metric_group_overall} metric: 1) FFMCNoon, 2) FFMC, 3) FFMC8B, 4) FFMC8A'
        logging.debug(log_info)
        
        external_product_id = 'obs'
        
        # handle not noon
        metric_group_sub1 = 'FFMC (not noon)'
        product_type = 'fire_fine_fuel_moisture_code'
        keys = ['FFMC','FFMC8B','FFMC8A'] # the order matters
        key_dict1 = self.get_hourly_weather_metrics(location_id, product_type, fire_datetime, external_product_id, metric_group_sub1, keys, n)
        
        # handle noon
        metric_group_sub2 = 'FFMC (noon)'
        new_product_type = 'daily_' + product_type
        the_metric_noon = self.get_daily_weather_metrics(location_id, new_product_type, fire_datetime, external_product_id, metric_group_sub2)
        key_dict2 = {'FFMCNoon':the_metric_noon}
        
        # merge 2 dicts
        key_dict2.update(key_dict1)
        
        return key_dict2
    
    
    def get_initial_spread_index_metrics(self, location_id, fire_datetime, n=8):
        '''
        FWSYS metric: Observed Initial Spread Index
        API product type: obs fire_initial_spread_index
        units: -
        
        4 metrics:
        1) ISINoon: Initial Spread Index at noon on day of fire
        2) ISI: Initial Spread Index at start time of fire
        3) ISI8B: ISI 8 hours before the start of the fire
        4) ISI8A: ISI 8 hours after the start of the fire
        '''
        metric_group_overall = 'Initial Spread Index'
        log_info = f'[INFO] Calculating {metric_group_overall} metric: 1) ISINoon, 2) ISI, 3) ISI8B, 4) ISI8A'
        logging.debug(log_info)
        
        external_product_id = 'obs'

        # handle not noon
        metric_group_sub1 = 'ISI (not noon)'
        product_type = 'fire_initial_spread_index'
        keys = ['ISI','ISI8B','ISI8A'] # the order matters
        key_dict1 = self.get_hourly_weather_metrics(location_id, product_type, fire_datetime, external_product_id, metric_group_sub1, keys, n)
        
        # handle noon
        metric_group_sub2 = 'ISI (noon)'
        new_product_type = 'daily_' + product_type
        the_metric_noon = self.get_daily_weather_metrics(location_id, new_product_type, fire_datetime, external_product_id, metric_group_sub2)
        key_dict2 = {'ISINoon':the_metric_noon}
        
        # merge 2 dicts
        key_dict2.update(key_dict1)
        
        return key_dict2
    
    
    
    
    def get_fire_weather_index_metrics(self, location_id, fire_datetime, n=8):
        '''
        FWSYS metric: Observed Fire Weather Index
        API product type: obs fire_weather_index
        units: -

        4 metrics:
        1) FWINoon: Fire weather index at noon on day of fire
        2) FWI: Fire weather index at start time of fire
        3) FWI8B: Fire weather index 8 hours before the start of the fire
        4) FWI8A: Fire weather index 8 hours after the start of the fire
        '''
        metric_group_overall = 'Fire Weather Index'
        log_info = f'[INFO] Calculating {metric_group_overall} metric: 1) FWINoon, 2) FWI, 3) FWI8B, 4) FWI8A'
        logging.debug(log_info)
        
        external_product_id = 'obs'
        
        # handle not noon
        metric_group_sub1 = 'FWI (not noon)'
        product_type = 'fire_weather_index'
        keys = ['FWI','FWI8B','FWI8A'] # the order matters
        key_dict1 = self.get_hourly_weather_metrics(location_id, product_type, fire_datetime, external_product_id, metric_group_sub1, keys, n)
        
        # handle noon
        metric_group_sub2 = 'FWI (noon)'
        new_product_type = 'daily_' + product_type
        the_metric_noon = self.get_daily_weather_metrics(location_id, new_product_type, fire_datetime, external_product_id, metric_group_sub2)
        key_dict2 = {'FWINoon':the_metric_noon}
        
        # merge 2 dicts
        key_dict2.update(key_dict1)
        
        return key_dict2
    
    
    def get_fire_danger_class_metrics(self, location_id, fire_datetime, fuel_type, n=8):
        '''
        FWSYS metric: Observed Forest/Grass/Scrub Fire Danger Class
        API product type: obs forest/grass/scrub_fire_danger_class
        units: -

        4 metrics:
        1) FDCNoon: Forest/Grass/Scrub Fire Danger Class at noon on day of fire
        2) FDC: Forest/Grass/Scrub Fire Danger Class at start time of fire
        3) FDC8B: Forest/Grass/Scrub Fire Danger Class 8 hours before the start of the fire
        4) FDC8A: Forest/Grass/Scrub Fire Danger Class 8 hours after the start of the fire
        '''
        if fuel_type in ['Forest','Grass','Scrub']:
            external_product_id = 'obs'
            
            if fuel_type == 'Forest':
                metric_group_overall = 'Forest Fire Danger Class'
                log_info = f'[INFO] Calculating {metric_group_overall} metric: 1) FFDCNoon, 2) FFDC, 3) FFDC8B, 4) FFDC8A'
                logging.debug(log_info)

                # handle not noon
                metric_group_sub1 = 'FFDC (not noon)'
                product_type = 'forest_fire_danger_class'

                # handle noon
                metric_group_sub2 = 'FFDC (noon)'
                product_type_noon = 'daily_' + product_type
            elif fuel_type == 'Grass':
                metric_group_overall = 'Grass Fire Danger Class'
                log_info = f'[INFO] Calculating {metric_group_overall} metric: 1) GFDCNoon, 2) GFDC, 3) GFDC8B, 4) GFDC8A'
                logging.debug(log_info)

                # handle not noon
                metric_group_sub1 = 'GFDC (not noon)'
                product_type = 'grass_fire_danger_class'
            
                # handle noon
                metric_group_sub2 = 'GFDC (noon)'
                product_type_noon = 'daily_' + product_type
            elif fuel_type == 'Scrub':
                metric_group_overall = 'Scrub Fire Danger Class'
                log_info = f'[INFO] Calculating {metric_group_overall} metric: 1) SFDCNoon, 2) SFDC, 3) SFDC8B, 4) SFDC8A'
                logging.debug(log_info)

                # handle not noon
                metric_group_sub1 = 'SFDC (not noon)'
                product_type = 'scrub_fire_danger_class'
                # handle noon
                metric_group_sub2 = 'SFDC (noon)'
                product_type_noon = 'daily_' + product_type
            else:
                pass
            
            keys = ['FDC','FDC8B','FDC8A'] # the order matters
            key_dict1 = self.get_hourly_weather_metrics(location_id, product_type, fire_datetime, external_product_id, metric_group_sub1, keys, n)
            the_metric_noon = self.get_daily_weather_metrics(location_id, product_type_noon, fire_datetime, external_product_id, metric_group_sub2)
            key_dict2 = {'FDCNoon':the_metric_noon}
            
            for key, value in key_dict2.items():
                if value!=-9999:
                    key_dict2[key] = int(value)
            
            # merge 2 dicts
            key_dict2.update(key_dict1)
            return key_dict2
        else:
            return {'FDCNoon':-9999, 'FDC':-9999,'FDC8B':-9999,'FDC8A':-9999}
    
    
    def get_head_fire_intensity_metrics(self, location_id, fire_datetime, fuel_type, n=8):
        '''
        FWSYS metric: Observed Forest/Grass/Scrub Head Fire Intensity
        API product type: obs forest/grass/scrub_head_fire_intensity
        units: kW/s

        4 metrics:
        1) HFINoon: Forest/Grass/Scrub Head Fire Intensity at noon on day of fire
        2) HFI: Forest/Grass/Scrub Head Fire Intensity at start time of fire
        3) HFI8B: Forest/Grass/Scrub Head Fire Intensity 8 hours before the start of the fire
        4) HFI8A: Forest/Grass/Scrub Head Fire Intensity 8 hours after the start of the fire
        '''
        if fuel_type in ['Forest','Grass','Scrub']:
            external_product_id = 'obs'
            
            if fuel_type == 'Forest':
                metric_group_overall = 'Forest Head Fire Intensity'
                log_info = f'[INFO] Calculating {metric_group_overall} metric: 1) FHFINoon, 2) FHFI, 3) FHFI8B, 4) FHFI8A'
                logging.debug(log_info)
                
                # handle not noon
                metric_group_sub1 = 'FHFI (not noon)'
                product_type = 'forest_head_fire_intensity'
        
                # handle noon
                metric_group_sub2 = 'FHFI (noon)'
                product_type_noon = 'daily_' + product_type
            elif fuel_type == 'Grass':
                metric_group_overall = 'Grass Head Fire Intensity'
                log_info = f'[INFO] Calculating {metric_group_overall} metric: 1) GHFINoon, 2) GHFI, 3) GHFI8B, 4) GHFI8A'
                logging.debug(log_info)

                # handle not noon
                metric_group_sub1 = 'GHFI (not noon)'
                product_type = 'grass_head_fire_intensity'

                # handle noon
                metric_group_sub2 = 'GHFI (noon)'
                product_type_noon = 'daily_' + product_type
            elif fuel_type == 'Scrub':
                metric_group_overall = 'Scrub Head Fire Intensity'
                log_info = f'[INFO] Calculating {metric_group_overall} metric: 1) SHFINoon, 2) SHFI, 3) SHFI8B, 4) SHFI8A'
                logging.debug(log_info)

                # handle not noon
                metric_group_sub1 = 'SHFI (not noon)'
                product_type = 'scrub_head_fire_intensity'

                # handle noon
                metric_group_sub2 = 'SHFI (noon)'
                product_type_noon = 'daily_' + product_type
            else:
                pass
            
            keys = ['HFI','HFI8B','HFI8A'] # the order matters
            key_dict1 = self.get_hourly_weather_metrics(location_id, product_type, fire_datetime, external_product_id, metric_group_sub1, keys, n)

            the_metric_noon = self.get_daily_weather_metrics(location_id, product_type_noon, fire_datetime, external_product_id, metric_group_sub2)
            key_dict2 = {'HFINoon':the_metric_noon}

            # merge 2 dicts
            key_dict2.update(key_dict1)

            # convert W/s to kW/s
            for key, value in key_dict2.items():
                if value!=-9999:
                    key_dict2[key] = round(value/1000,2)
                    # key_dict2[key] = value/1000
            return key_dict2
        else:
            return {'HFINoon':-9999, 'HFI':-9999,'HFI8B':-9999,'HFI8A':-9999}
        
    
    def get_rate_of_spread_metrics(self, location_id, fire_datetime, fuel_type, n=8):
        '''
        FWSYS metric: Observed Forest/Grass/Scrub Rate Of Spread
        API product type: obs forest/frass/scrub_fire_rate_of_spread
        units: m/hr

        4 metrics:
        1) RSNoon: Forest/Grass/Scrub Rate of Spread at noon on day of fire
        2) RS: Forest/Grass/Scrub Rate of Spread at start time of fire
        3) RS8B: Forest/Grass/Scrub Rate of Spread 8 hours before the start of the fire
        4) RS8A: Forest/Grass/Scrub Rate of Spread 8 hours after the start of the fire
        '''
        
        if fuel_type in ['Forest','Grass','Scrub']:
            external_product_id = 'obs'
            
            if fuel_type == 'Forest':
                metric_group_overall = 'Forest Rate Of Spread'
                log_info = f'[INFO] Calculating {metric_group_overall} metric: 1) FRSNoon, 2) FRS, 3) FRS8B, 4) FRS8A'
                logging.debug(log_info)

                # handle not noon
                metric_group_sub1 = 'FRS (not noon)'
                product_type = 'forest_fire_rate_of_spread'

                # handle noon
                metric_group_sub2 = 'FRS (noon)'
                product_type_noon = 'daily_' + product_type
            elif fuel_type == 'Grass':
                metric_group_overall = 'Grass Rate Of Spread'
                log_info = f'[INFO] Calculating {metric_group_overall} metric: 1) GRSNoon, 2) GRS, 3) GRS8B, 4) GRS8A'
                logging.debug(log_info)

                # handle not noon
                metric_group_sub1 = 'GRS (not noon)'
                product_type = 'grass_fire_rate_of_spread'

                # handle noon
                metric_group_sub2 = 'GRS (noon)'
                product_type_noon = 'daily_' + product_type
            elif fuel_type == 'Scrub':
                metric_group_overall = 'Scrub Rate Of Spread'
                log_info = f'[INFO] Calculating {metric_group_overall} metric: 1) SRSNoon, 2) SRS, 3) SRS8B, 4) SRS8A'
                logging.debug(log_info)

                # handle not noon
                metric_group_sub1 = 'SRS (not noon)'
                product_type = 'scrub_fire_rate_of_spread'

                # handle noon
                metric_group_sub2 = 'SRS (noon)'
                product_type_noon = 'daily_' + product_type
            else:
                pass
            
            keys = ['ROS','ROS8B','ROS8A'] # the order matters
            key_dict1 = self.get_hourly_weather_metrics(location_id, product_type, fire_datetime, external_product_id, metric_group_sub1, keys, n)
            the_metric_noon = self.get_daily_weather_metrics(location_id, product_type_noon, fire_datetime, external_product_id, metric_group_sub2)
            key_dict2 = {'ROSNoon':the_metric_noon}
            
            # merge 2 dicts
            key_dict2.update(key_dict1)

            # convert m/s to m/hr
            for key, value in key_dict2.items():
                if value!=-9999:
                    key_dict2[key] = value*60*60
        
            return key_dict2
        else:
            return {'ROSNoon':-9999, 'ROS':-9999,'ROS8B':-9999,'ROS8A':-9999}
        
         
    def get_duff_moisture_code_metrics(self, location_id, fire_datetime):
        '''
        FWSYS metric: Observed Daily Duff Moisture Code
        API product type: obs daily_fire_duff_moisture_code
        units: -

        1 metrics:
        1) DMCNoon: Duff Moisture Code at noon on day of fire
        '''
        metric_group = 'Duff Moisture Code'
        log_info = f'[INFO] Calculating {metric_group} metric: 1) DMCNoon'
        logging.debug(log_info)
        
        product_type = 'daily_fire_duff_moisture_code'
        external_product_id = 'obs'
        
        return {'DMCNoon': self.get_daily_weather_metrics(location_id, product_type, fire_datetime, external_product_id, metric_group)}
        
    
    def get_drought_code_metrics(self, location_id, fire_datetime):
        '''
        FWSYS metric: Observed Daily Drought Code
        API product type: obs daily_fire_drought_code
        units: -

        1 metrics:
        1) DCNoon: Drought Code at noon on day of fire
        '''
        metric_group = 'Drought Code'
        log_info = f'[INFO] Calculating {metric_group} metric: 1) DCNoon'
        logging.debug(log_info)
        
        product_type = 'daily_fire_drought_code'
        external_product_id = 'obs'
        
        return {'DCNoon': self.get_daily_weather_metrics(location_id, product_type, fire_datetime, external_product_id, metric_group)}
    
    
    def get_build_up_index_metrics(self, location_id, fire_datetime):
        '''
        FWSYS metric: Observed Daily Build Up Index
        API product type: obs daily_fire_build_up_index
        units: -

        1 metrics:
        1) BUINoon: Buildup Index at noon on day of fire
        '''
        metric_group = 'Build Up Index'
        log_info = f'[INFO] Calculating {metric_group} metric: 1) BUINoon'
        logging.debug(log_info)
        
        product_type = 'daily_fire_build_up_index'
        external_product_id = 'obs'
        
        return {'BUINoon': self.get_daily_weather_metrics(location_id, product_type, fire_datetime, external_product_id, metric_group)}
    
    
    def get_fire_severity_rating_metrics(self, location_id, fire_datetime):
        '''
        FWSYS metric: Observed Daily Fire Severity Rating
        API product type: obs daily_fire_severity_rating
        units: -

        1 metrics:
        1) DFSR: Daily Fire Severity Rating. At noon on day of fire
        '''
        metric_group = 'Fire Severity Rating'
        log_info = f'[INFO] Calculating {metric_group} metric: 1) DSRNoon'
        logging.debug(log_info)
        
        product_type = 'daily_fire_severity_rating'
        external_product_id = 'obs'
        
        return {'DSRNoon': self.get_daily_weather_metrics(location_id, product_type, fire_datetime, external_product_id, metric_group)}
    
    
    def get_fuelclass_by_landcovertype_metrics(self, landcover_type):
        '''
        get fuelclass by landcovertype
        '''
        log_info = '[INFO] Calculating fuelclass metric: 1) FuelClass'
        logging.debug(log_info)
        
        if landcover_type not in self.landcovertype_to_fuelclass:
            return {'FuelClass': '-9999'}
        else:
            return {'FuelClass': self.landcovertype_to_fuelclass[landcover_type]}
        
    
    def get_precipitation_amount_metrics(self, location_id, fire_datetime):
        '''
        FWSYS metric: Observed daily precipitation amount
        API product type: CliDB precipitation_amount
        units: mm
        
        4 metrics:
        1) PrecipNoon: 24 hr precipitation up to noon the day of the fire
        2) Precip24hr: 24 hr precipitation up to the start time of the fire
        3) Precip48hr: 48 hr precipitation up to the start time of the fire
        4) Precip72hr: 72 hr precipitation up to the start time of the fire
        '''
        log_info = '[INFO] Calculating precipitation amount metric: 1) PrecipNoon, 2) Precip24hr, 3) Precip48hr, 4) Precip72hr'
        logging.debug(log_info)
        
        product_type = 'daily_precipitation_amount'
        external_product_id = 'CliDB'
        
        precip_noon_24hr = precip_24hr = precip_48hr = precip_72hr = -9999
        
        ################# step 1: process precip_noon_24hr
        noon_datetime = fire_datetime.replace(hour=12, minute=0, second=0)
        data_noon = self.retrieve_observations(location_id, product_type, noon_datetime, noon_datetime, external_product_id)
        if len(data_noon) == 1:
            precip_noon_24hr = data_noon[0]['value']
        elif len(data_noon) == 0:
            log_info = '[WARNING] Precip noon has no noon data'
            logging.debug(log_info)
        else:
            error_message = '[ERROR] The program has a bug when get precip noon data.'
            raise RuntimeError(error_message)
            
        ################# step 2: process precip_24hr & precip_48hr & precip_72hr
        # 24 hr
        # remove the minutes.
        fire_datetime_of_this_hour = self.util.get_datetime_of_this_hour(fire_datetime)
        data_all_1 = self.retrieve_observations(location_id, product_type, fire_datetime_of_this_hour, fire_datetime_of_this_hour, external_product_id)
        #print('process 24 hr before')
        #print(f'get_precipitation_amount(), Fire date is {fire_datetime}. get data from {fire_datetime_of_this_hour} to {fire_datetime_of_this_hour}')
        #print('get_precipitation_amount() data_all_1', data_all_1)
        if len(data_all_1) == 1:
            tmp = data_all_1[0]
            precip_24hr = tmp['value']
        else:
            log_info = '[WARNING] precipitation amount 24-hours-before got no data.'
            logging.debug(log_info)
        
        # 48 hr
        if precip_24hr != -9999:
            fire_datetime_24hr_before = self.util.get_n_hours_before_the_datetime(fire_datetime_of_this_hour, 24)
            data_all_2 = self.retrieve_observations(location_id, product_type, fire_datetime_24hr_before, fire_datetime_24hr_before, external_product_id)
            #print('process 48 hr before')
            #print(f'get_precipitation_amount(), Fire date is {fire_datetime}. get data from {fire_datetime_24hr_before} to {fire_datetime_24hr_before}')
            #print('get_precipitation_amount() data_all_2', data_all_2)

            if len(data_all_2) == 1:
                tmp = data_all_2[0]
                precip_48hr = tmp['value']
            else:
                log_info = '[WARNING] precipitation amount 24-hours-before got data, but 48-hours-before got no data.'
                logging.debug(log_info)
            
        # 72 hr
        if precip_24hr != -9999 and precip_48hr != -9999:
            fire_datetime_48hr_before = self.util.get_n_hours_before_the_datetime(fire_datetime_of_this_hour, 48)
            data_all_3 = self.retrieve_observations(location_id, product_type, fire_datetime_48hr_before, fire_datetime_48hr_before, external_product_id)
            #print('process 72 hr before')
            #print(f'get_precipitation_amount(), Fire date is {fire_datetime}. get data from {fire_datetime_48hr_before} to {fire_datetime_48hr_before}')
            #print('get_precipitation_amount() data_all_3', data_all_3)

            if len(data_all_3) == 1:
                tmp = data_all_3[0]
                precip_72hr = tmp['value']
            else:
                log_info = '[WARNING] precipitation amount 24-hours-before and 48-hours-before both got data, but 72-hours-before got no data.'
                logging.debug(log_info)
        
        # print(f'24={precip_24hr}, 48={precip_48hr},72={precip_72hr}')    
        
        # return
        precip_48hr_total = precip_48hr + precip_24hr
        if precip_48hr_total<0:
            precip_48hr_total = -9999
        
        precip_72hr_total = precip_72hr + precip_48hr_total
        if precip_72hr_total<0:
            precip_72hr_total = -9999
            
        return {'PrecipNoon':precip_noon_24hr, 'Precip24hr':precip_24hr, 'Precip48hr': precip_48hr_total, 'Precip72hr': precip_72hr_total}
        
        
    def get_days_no_rain_metrics(self, location_id, fire_datetime):
        '''
        FWSYS metric: Observed daily precipitation amount
        API product type: CliDB precipitation_amount
        units: mm
        
        3 metrics:
        1) NoRain1: Number of days prior to the fire without a total rainfall of more than 0.5mm
        2) NoRain2: Number of days prior to the fire without a total rainfall of more than 0.5mm on 2 days
        3) NoRain3: Number of days prior to the fire without a total rainfall of more than 0.5mm on 3 days
        '''
        log_info = '[INFO] Calculating days no rain metric: 1) NoRain1, 2) NoRain2, 3) NoRain3'
        logging.debug(log_info)
        
        product_type = 'daily_precipitation_amount'
        external_product_id = 'CliDB'
        
        days_no_rain_1 = days_no_rain_2 = days_no_rain_3 = -9999
        
        # calculate start time and end time as API params
        # remove the minutes.
        fire_datetime_of_this_hour = self.util.get_datetime_of_this_hour(fire_datetime)
        datetime_start = self.util.get_n_hours_before_the_datetime(fire_datetime_of_this_hour, 24*90) # 3 months ago
        # print(f'start={datetime_start}, end={fire_datetime_of_this_hour}')
        # get data
        data_all = self.retrieve_observations(location_id, product_type, datetime_start, fire_datetime_of_this_hour, external_product_id)
        
        if len(data_all) == 0:# if no data is found
            log_info = '[WARNING] Days no rain got no data.'
            logging.debug(log_info)
        else: # if data is found
            data_daily_original = [d for d in data_all if (d['date'].hour == fire_datetime_of_this_hour.hour and d['date'].minute == 0)]
            # print(f'get_days_no_rain_metrics(), data_daily_original={data_daily_original}')
            # filter those that precip amount <= 0.5mm
            data_daily = [i for i in data_daily_original if i['value']>0.5]
            data_daily.reverse()
            # print(f'get_days_no_rain_metrics(), data_daily={data_daily}')
            if len(data_daily)==0:
                pass
            elif len(data_daily) == 1:
                time_difference_1 = fire_datetime_of_this_hour - data_daily[0]['date']
                days_no_rain_1 = time_difference_1.days
            elif len(data_daily) == 2:
                time_difference_1 = fire_datetime_of_this_hour - data_daily[0]['date']
                days_no_rain_1 = time_difference_1.days
                time_difference_2 = fire_datetime_of_this_hour - data_daily[1]['date']
                days_no_rain_2 = time_difference_2.days
            else: # >=3
                data_daily = data_daily[:3]
                # calculate metrics
                time_difference_1 = fire_datetime_of_this_hour - data_daily[0]['date']
                days_no_rain_1 = time_difference_1.days
                time_difference_2 = fire_datetime_of_this_hour - data_daily[1]['date']
                days_no_rain_2 = time_difference_2.days
                time_difference_3 = fire_datetime_of_this_hour - data_daily[2]['date']
                days_no_rain_3 = time_difference_3.days

        # return    
        return {'NoRain1': days_no_rain_1, 'NoRain2': days_no_rain_2, 'NoRain3': days_no_rain_3}
    
    def get_SOI_ENSO_metrics(self, fire_datetime):
        '''
        Data come from Australia Bureau of Meteorology, not NIWA
        website: http://www.bom.gov.au/climate/enso/soi/
        
        2 metrics:
        1) SOI: Southern Oscillation Index
        2) ENSO: The climatological season (El Nino, La Nina or Normal)
        '''
        log_info = '[INFO] Calculating SOI and ENSO metric: 1) SOI, 2) ENSO'
        logging.debug(log_info)
        
        year_month_str = f"{fire_datetime.year}{fire_datetime.strftime('%m')}"
        year_month_end_season_str = self.util.get_date_at_end_of_season(fire_datetime.year, fire_datetime.month)
        # print(f'year_month_end_season_str={year_month_end_season_str}')
        soi_value = self.soi_monthly_df.loc[year_month_str][0]
        enso_value = self.enso_df.loc[year_month_end_season_str, 'enso']
        
        if np.isnan(soi_value):
            print(year_month_str)
            print(year_month_end_season_str)
            print(soi_value)
            print(enso_value)

        return {'SOI': soi_value, 'ENSO': enso_value}
    