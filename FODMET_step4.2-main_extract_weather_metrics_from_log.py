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
weather_metric_file_path = settings.get('Data', 'weather_metric_file_path')
weather_metric_log_path = settings.get('Log', 'weather_metric_log_path')

########## Step 1: backup existing weather metrics, then delete
# backup
dot_index = weather_metric_file_path.rfind(".")
weather_metric_file_path = f'{weather_metric_file_path[:dot_index]}_{date_range}{weather_metric_file_path[dot_index:]}'

if os.path.exists(weather_metric_file_path):
    log_info = f'[INFO] Please backup the the csv file: {weather_metric_file_path}, because we will delete it and then renegerate it.'
    print(log_info)
    
    input('[INFO] Press Enter to continue...')

# delete
try:
    if os.path.exists(weather_metric_file_path):
        os.remove(weather_metric_file_path)

        log_info = f"[INFO] Deleted {weather_metric_file_path}"
        print(log_info)
except Exception as e:
    error_message = f"[ERROR] Failed to delete {weather_metric_file_path}, the error message is: {str(e)}"
    print(error_message)
    raise RuntimeError(error_message)


########## Step 2: extract data from log file
log_info = '[INFO] Begin to extract weather metrics from log files.'
print(log_info)
#print('test1')
dot_index = weather_metric_log_path.rfind(".")
weather_metric_log_path = f'{weather_metric_log_path[:dot_index]}_{date_range}{weather_metric_log_path[dot_index:]}'
#print('test2')
# begin to extract
pattern = r'\[Weather Data\](.*)'
weather_metrics_list = [] # store all data
#print('test3')
with open(weather_metric_log_path, 'r') as file:
    lines = file.readlines()
print('test4')
# loop every line
for line in lines:
    match = re.search(pattern, line)
    if match:
        # get matched content
        data_string = match.group(1).strip()
        # convert it as dict
        try:
            data_dict = ast.literal_eval(data_string)
            weather_metrics_list.append(data_dict)
        except Exception as e:
            error_message = f"[ERROR] There is an error: {str(e)}"
            print(error_message)
    
########## Step 3: Save data into csv file
#print(weather_metrics_list)
log_info = f'[INFO] Saving weather metrics into {weather_metric_file_path}.'
print(log_info)
util.save_list_to_csv(weather_metric_file_path, weather_metrics_list)


log_info = f'[INFO] Extracted {len(weather_metrics_list)} observations.'
print(log_info)

print('[INFO] The weather metrics data are extracted from log file. Please proceed to the next step.')








