# import libraries
import os
import re
import ast
from FODMET_config_settings import Settings
from FODMET_utils import Util


config_path = 'FODMET_config.ini'
# instance of classes
config_manager = Settings(config_path)
settings = config_manager.get_config()
util = Util()


# get easily changed variables from configuration file
date_range = settings.get('RUN', 'date_range')
suitable_weather_station_file_path = settings.get('Data', 'suitable_weather_station_file_path')
suitable_weather_station_log_path = settings.get('Log', 'suitable_weather_station_log_path')


########## Step 1: backup existing suitable weather stations, then delete
# backup
dot_index = suitable_weather_station_file_path.rfind(".")
suitable_weather_station_file_path = f'{suitable_weather_station_file_path[:dot_index]}_{date_range}{suitable_weather_station_file_path[dot_index:]}'
if os.path.exists(suitable_weather_station_file_path):
    log_info = f'[INFO] Please backup the the csv file: {suitable_weather_station_file_path}, because we will delete it and then renegerate it.'
    print(log_info)
    
    input('[INFO] Press Enter to continue...')

# delete
try:
    if os.path.exists(suitable_weather_station_file_path):
        os.remove(suitable_weather_station_file_path)
        log_info = f"[INFO] Deleted {suitable_weather_station_file_path}"
        print(log_info)
except Exception as e:
    error_message = f"[ERROR] Failed to delete {suitable_weather_station_file_path}, the error message is: {str(e)}"
    print(error_message)
    raise RuntimeError(error_message)


########## Step 2: extract data from log file
log_info = '[INFO] Begin to extract weather stations from log files.'
print(log_info)

dot_index = suitable_weather_station_log_path.rfind(".")
suitable_weather_station_log_path = f'{suitable_weather_station_log_path[:dot_index]}_{date_range}{suitable_weather_station_log_path[dot_index:]}'

# begin to extract
pattern = r'\[Weather Data\](.*)'
weather_station_list = [] # store all data

with open(suitable_weather_station_log_path, 'r') as file:
    lines = file.readlines()

# loop every line
for line in lines:
    match = re.search(pattern, line)
    if match:
        # get matched content
        data_string = match.group(1).strip()
        # convert it as dict
        try:
            data_dict = ast.literal_eval(data_string)
            weather_station_list.append(data_dict)
        except Exception as e:
            error_message = f"[ERROR] There is an error: {str(e)}"
            print(error_message)


########## Step 3: Save data into csv file

log_info = f'[INFO] Saving suitable weather stations into {suitable_weather_station_file_path}.'
print(log_info)
util.save_list_to_csv(suitable_weather_station_file_path, weather_station_list)

log_info = f'[INFO] Extracted {len(weather_station_list)} observations.'
print(log_info)

print('[INFO] The suitable weather stations data is extracted from log file. Please proceed to the next step.')
