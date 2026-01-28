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
log_path = settings.get('Log', 'soi_metric_log_path')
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
## clear log content before running the program
with open(log_path, 'w'):
    pass


# retrieve data
dot_index = suitable_weather_station_file_path.rfind(".")
suitable_weather_station_file_path = f'{suitable_weather_station_file_path[:dot_index]}_{date_range}{suitable_weather_station_file_path[dot_index:]}'
df = pd.read_csv(suitable_weather_station_file_path, na_values=[-999, -9999, "-999", "-9999"], dtype={'Time':str, 'WxId':str})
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
    try:
        fire_datetime, _ = util.get_datetime_by_year_month_day_hour_minute(row['Year'], row['Month'], row['Day'], row['Time'])

        progress_percentage = (index+1)*100/data_count
        progress_percentage = round(progress_percentage, 2) # keep 2 decimals
        log_info_1 = f"[INFO] Processing {index+1}/{data_count} ({progress_percentage}%). "
        log_info_2 = f"At {row['Year']}-{row['Month']}-{row['Day']} {row['Time'][:2]}:{row['Time'][2:]}, "
        log_info_3 = f"ID={row['ID']}"
        log_info = log_info_1 + log_info_2 + log_info_3 + '\n'
        logging.info(log_info)
        print(log_info, flush=True)
        
        
        ############# calculate metrics ##################        
        # SOI & ENSO
        metric_soi_enso = fwsys.get_SOI_ENSO_metrics(fire_datetime)
        each_observation_dict.update(metric_soi_enso)
        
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
