# import libraries
from FODMET_config_settings import Settings
from FODMET_utils import Util
from FODMET_niwa_fwsys import FWSYS
import pandas as pd
import time
import sys
import logging


args = sys.argv
config_path = 'FODMET_config.ini'
# instance class
config_manager = Settings(config_path)
settings = config_manager.get_config()
util = Util()
fwsys = FWSYS(settings, util)


# get easily changed variables from configuration file
maximum_neighbour_to_try = int(settings.get('Data', 'maximum_neighbour_to_try'))
if len(args)>1:
    suitable_weather_station_missing_obs_path = settings.get('Temp', 'suitable_weather_station_missing_obs_path')
else:
    fenz_dataset_path = settings.get('FOD', 'fenz_dataset_path')
log_path = settings.get('Log', 'suitable_weather_station_log_path')
date_range = settings.get('RUN', 'date_range')


# get date range. We only retrieve data whtin this period
tmp = date_range.split('~')
start_date_str = tmp[0]
end_date_str = tmp[1]
start_date = pd.to_datetime(start_date_str)
end_date = pd.to_datetime(end_date_str)


# set logging format
dot_index = log_path.rfind(".")
if len(args)>1:
    log_path = f'{log_path[:dot_index]}_fix_{date_range}{log_path[dot_index:]}'
else:
    log_path = f'{log_path[:dot_index]}_{date_range}{log_path[dot_index:]}'

logging.basicConfig(
    filename = log_path,
    level=logging.DEBUG,
    # format='%(asctime)s - %(levelname)s - %(message)s'
    format='%(asctime)s - %(message)s'
)
# clear log content before running the program
with open(log_path, 'w'):
    pass


# filter the data that needs to be retrieved
if len(args)>1:
    dot_index = suitable_weather_station_missing_obs_path.rfind(".")
    suitable_weather_station_missing_obs_path = f'{suitable_weather_station_missing_obs_path[:dot_index]}_{date_range}{suitable_weather_station_missing_obs_path[dot_index:]}'
    df = pd.read_csv(suitable_weather_station_missing_obs_path, dtype={'Time': str, 'LandCvr':str})
else:
    df = pd.read_csv(fenz_dataset_path, usecols=['ID', 'Lat', 'Lon', 'Year', 'Month', 'Day', 'Time', 'LandCvr'], dtype={'Time': str, 'LandCvr':str})
    df['Date'] = pd.to_datetime(df[['Year', 'Month', 'Day']])
    df = df[(df['Date'] >= start_date) & (df['Date'] <= end_date)]
    df = df.reset_index(drop=True)

data_count = df.shape[0] # number of observations

if len(args)>1:
    log_info = f'[INFO] Getting missing suitable weather station for each fire event from {start_date_str} to {end_date_str}. There are {data_count} missing observations.\n'
else:
    log_info = f'[INFO] Getting suitable weather station for each fire event from {start_date_str} to {end_date_str}. There are {data_count} observations.\n'
print(log_info)
logging.info(log_info)


# begin to retrieve data
start_time = time.time() # calculate how long the program runs
for index, row in df.iterrows():
    each_observation_dict = {}
    each_observation_dict['ID'] = row['ID']
    try:
        # get datetime
        #print(row['Year'], row['Month'],row['Day'],row['Time'])
        fire_datetime, _ = util.get_datetime_by_year_month_day_hour_minute(row['Year'], row['Month'], row['Day'], row['Time'])
        _, timezone_hour = util.get_datetime_by_year_month_day_hour_minute(row['Year'], row['Month'], row['Day'], '12:00')

        # get station name and id and zone
        (location_id, station_name, eId, zone_name) = fwsys.get_weather_zone_station_all_info(row['Lat'], row['Lon'])

        progress_percentage = (index+1)*100/data_count
        progress_percentage = round(progress_percentage, 2) # keep 2 decimals
        log_info_1 = f"[INFO] Processing {index+1}/{data_count} ({progress_percentage}%). ID={row['ID']}, "
        log_info_2 = f"at {row['Year']}-{row['Month']}-{row['Day']} {row['Time'][:2]}:{row['Time'][2:]}, "
        log_info_3 = f'station name={station_name}, location id={location_id}'
        log_info = log_info_1 + log_info_2 + log_info_3 + '\n'
        logging.info(log_info)
        print(log_info, flush=True)
        
        each_observation_dict['Year'] = row['Year']
        each_observation_dict['Month'] = row['Month']
        each_observation_dict['Day'] = row['Day']
        each_observation_dict['Time'] = row['Time']
        
        # main logic
        is_ok = fwsys.all_key_metrics_ok(location_id, fire_datetime, timezone_hour)
        if is_ok: # if all key metrics have data
            each_observation_dict['ClimZnName'] = zone_name
            metric_weather_zone_station = fwsys.get_weather_zone_station_metrics(station_name, location_id)
            print(metric_weather_zone_station)
            each_observation_dict.update(metric_weather_zone_station)
            tmp_log_info = '[INFO] Key metrics are all found in its own station.'
            logging.debug(tmp_log_info)
        else: # reply on its neighbours
            each_observation_dict['ClimZnName'] = "-9999"
            if eId not in fwsys.weather_station_neighbour_dict: # this station has no neighbour
                warning_info = "[WARNING] Not all key metrics have data in this station, but it has no neighbours."
                logging.debug(warning_info)
                metric_weather_zone_station = fwsys.get_weather_zone_station_metrics('-9999', '-9999')
                each_observation_dict.update(metric_weather_zone_station)
            else: # Luckily, this station has neighbour
                warning_info = f"[WARNING] Not all key metrics have data in this station, so try to find data in its {len(fwsys.weather_station_neighbour_dict[eId])} neighbours."
                logging.debug(warning_info)
                neighbour_list = fwsys.weather_station_neighbour_dict[eId]

                finally_found_a_neighbour = False
                for i in range(len(neighbour_list)):
                    print(i)
                    if i >=maximum_neighbour_to_try:
                        finally_found_a_neighbour = False
                        break
                    
                    temp_station_name = fwsys.eId_to_stationName[neighbour_list[i]]
                    temp_location_id = fwsys.eId_to_locationId[neighbour_list[i]]
                    tmp_log_info = f'[INFO] Trying its neighbour-{i+1}: {temp_station_name}'
                    logging.debug(tmp_log_info)
                    temp_is_ok = fwsys.all_key_metrics_ok(temp_location_id, fire_datetime, timezone_hour)
                    if temp_is_ok:
                        tmp_log_info = f'[INFO] Successfully found a neighbour after {i+1} try.'
                        logging.debug(tmp_log_info)
                        metric_weather_zone_station = fwsys.get_weather_zone_station_metrics(temp_station_name, temp_location_id)
                        each_observation_dict.update(metric_weather_zone_station)
                        finally_found_a_neighbour = True
                        break
                
                if not finally_found_a_neighbour:
                    warning_info = f"[WARNING] No suitable neighbour was found after {i+1} try."
                    logging.debug(warning_info)
                    metric_weather_zone_station = fwsys.get_weather_zone_station_metrics('-9999', '-9999')
                    each_observation_dict.update(metric_weather_zone_station)
        
        # when data is downloaded, save it info log file
        each_observation_dict['LandCvr'] = row['LandCvr']
        data_info = f'[Weather Data]{each_observation_dict}'
        logging.info(data_info)
        
        print()
        logging.info('\n')
    except Exception as e:
        error_info = f'[ERROR] Skip this observation because of an unexpected error, the error is: {str(e)}'
        print(error_info)
        logging.error(error_info)
        time.sleep(2) # The most possible error reason is that NIWA server terminates the requests, so just sleep 2 seconds


end_time = time.time()
log_info = f'\n\n[INFO] Program runs {int((end_time-start_time)/60)} minutes.'
print(log_info)
logging.info(log_info)
