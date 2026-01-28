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
log_path = settings.get('Log', 'weather_metric_log_path')
if len(args)>1:
    suitable_weather_station_file_path = settings.get('Temp', 'weather_metric_missing_obs_path')
else:
    suitable_weather_station_file_path = settings.get('Data', 'suitable_weather_station_file_path')
date_range = settings.get('RUN', 'date_range')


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


# retrieve data
dot_index = suitable_weather_station_file_path.rfind(".")
suitable_weather_station_file_path = f'{suitable_weather_station_file_path[:dot_index]}_{date_range}{suitable_weather_station_file_path[dot_index:]}'
df = pd.read_csv(suitable_weather_station_file_path, na_values=[-999, -9999, "-999", "-9999"], dtype={'Time':str, 'WxId':str})
df = df[df['WxName'].notna()] # filter those that have station name (aka. station id)
df = df.reset_index(drop=True)
data_count = df.shape[0] # number of observations

tmp = date_range.split('~')
start_date_str = tmp[0]
end_date_str = tmp[1]
if len(args)>1:
    log_info = f'[INFO] Getting missing weather metrics for each fire event from {start_date_str} to {end_date_str}. There are {data_count} missing observations.\n'
else:
    log_info = f'[INFO] Getting weather metrics for each fire event from {start_date_str} to {end_date_str}. There are {data_count} observations.\n'
print(log_info)
logging.info(log_info)

start_time = time.time() # calculate how long the program runs
for index, row in df.iterrows():
    each_observation_dict = {}
    each_observation_dict['ID'] = row['ID']
    location_id = int(row['WxID'])
    try:
        fire_datetime, _ = util.get_datetime_by_year_month_day_hour_minute(row['Year'], row['Month'], row['Day'], row['Time'])

        progress_percentage = (index+1)*100/data_count
        progress_percentage = round(progress_percentage, 2) # keep 2 decimals
        log_info_1 = f"[INFO] Processing {index+1}/{data_count} ({progress_percentage}%). "
        log_info_2 = f"At {row['Year']}-{row['Month']}-{row['Day']} {row['Time'][:2]}:{row['Time'][2:]}, "
        log_info_3 = f"ID={row['ID']}, Station Name={row['WxName']}, Station Id={row['WxID']}"
        log_info = log_info_1 + log_info_2 + log_info_3 + '\n'
        logging.info(log_info)
        print(log_info, flush=True)
        
        
        ############# calculate metrics ##################
        # fuel type
        metric_fuel_type = fwsys.get_fuelclass_by_landcovertype_metrics(row['LandCvr'])
        each_observation_dict.update(metric_fuel_type)        

        # temperature
        metric_air_temperature = fwsys.get_air_temperature_metrics(location_id, fire_datetime)
        each_observation_dict.update(metric_air_temperature)
        
        # relative humidity
        metric_hr = fwsys.get_relative_humidity_metrics(location_id, fire_datetime)
        each_observation_dict.update(metric_hr)
        
        # wind speed
        metric_ws = fwsys.get_wind_speed_metrics(location_id, fire_datetime)
        each_observation_dict.update(metric_ws)
        
        # wind direction
        metric_wind_direction = fwsys.get_wind_direction_metrics(location_id, fire_datetime)
        each_observation_dict.update(metric_wind_direction)
                
        # soil moisture
        metric_soil_moisture = fwsys.get_soil_moisture_metrics(location_id, fire_datetime)
        each_observation_dict.update(metric_soil_moisture)
        
        # soil temperature
        metric_soil_temperature = fwsys.get_soil_temperature_metrics(location_id, fire_datetime)
        each_observation_dict.update(metric_soil_temperature)
                
        # ffmc
        metric_ffmc = fwsys.get_fine_fuel_moisture_code_metrics(location_id, fire_datetime)
        each_observation_dict.update(metric_ffmc)
        
        # isi
        metric_isi = fwsys.get_initial_spread_index_metrics(location_id, fire_datetime)
        each_observation_dict.update(metric_isi)
        
        # fwi
        metric_fwi = fwsys.get_fire_weather_index_metrics(location_id, fire_datetime)
        each_observation_dict.update(metric_fwi)      

        if row['LandCvr'] not in fwsys.landcovertype_to_fuelclass:
            fuel_type = '-9999'
        else:
            fuel_type = fwsys.landcovertype_to_fuelclass[row['LandCvr']]
        # fdc
        metric_fdc = fwsys.get_fire_danger_class_metrics(location_id, fire_datetime, fuel_type)
        each_observation_dict.update(metric_fdc)
        # hfi
        metric_hfi = fwsys.get_head_fire_intensity_metrics(location_id, fire_datetime, fuel_type)
        each_observation_dict.update(metric_hfi)
        # rs
        metric_rs = fwsys.get_rate_of_spread_metrics(location_id, fire_datetime, fuel_type)
        each_observation_dict.update(metric_rs)
        # dmc
        metric_dmc = fwsys.get_duff_moisture_code_metrics(location_id, fire_datetime)
        each_observation_dict.update(metric_dmc)
        # dc
        metric_dc = fwsys.get_drought_code_metrics(location_id, fire_datetime)
        each_observation_dict.update(metric_dc)
        # bui
        metric_bui = fwsys.get_build_up_index_metrics(location_id, fire_datetime)
        each_observation_dict.update(metric_bui)
        # dsr
        metric_dsr = fwsys.get_fire_severity_rating_metrics(location_id, fire_datetime)
        each_observation_dict.update(metric_dsr)
        
        # precipitation amount
        metric_precipitation_amount = fwsys.get_precipitation_amount_metrics(location_id, fire_datetime)
        each_observation_dict.update(metric_precipitation_amount)
        
        # days no rain
        metric_days_no_rain = fwsys.get_days_no_rain_metrics(location_id, fire_datetime)
        each_observation_dict.update(metric_days_no_rain)
        
#        # SOI & ENSO   - moved to FODMET_step4.4 & 4.5 so that this still gets calculated even when there is no weather station. 
#        metric_soi_enso = fwsys.get_SOI_ENSO_metrics(fire_datetime)
#        each_observation_dict.update(metric_soi_enso)
        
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
