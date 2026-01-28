############# Purpose ###################
'''
I used try...catch... machanism to skip this observation when there is an error, which lead to missing observations.
'''

# import libraries
import pandas as pd
from FODMET_config_settings import Settings
from FODMET_utils import Util

# instance of classes
config_path = 'FODMET_config.ini'
config_manager = Settings(config_path)
settings = config_manager.get_config()
util = Util()


# get easily changed variables from configuration file
date_range = settings.get('RUN', 'date_range')
weather_metric_file_path = settings.get('Data', 'weather_metric_file_path')
suitable_weather_station_file_path = settings.get('Data', 'suitable_weather_station_file_path')
weather_metric_missing_obs_path = settings.get('Temp', 'weather_metric_missing_obs_path')


# get date range. We only retrieve data whtin this period
tmp = date_range.split('~')
start_date_str = tmp[0]
end_date_str = tmp[1]
start_date = pd.to_datetime(start_date_str)
end_date = pd.to_datetime(end_date_str)


############## Step 1: read csv file
# weather metrics
dot_index = weather_metric_file_path.rfind(".")
weather_metric_file_path = f'{weather_metric_file_path[:dot_index]}_{date_range}{weather_metric_file_path[dot_index:]}'
weather_metrics_df = pd.read_csv(weather_metric_file_path, usecols=["ID"])

# suitable weather stations
dot_index = suitable_weather_station_file_path.rfind(".")
suitable_weather_station_file_path = f'{suitable_weather_station_file_path[:dot_index]}_{date_range}{suitable_weather_station_file_path[dot_index:]}'
weather_stations_df = pd.read_csv(suitable_weather_station_file_path, na_values=[-999, -9999, "-999", "-9999"], dtype={'Time':str, 'WxId':str})
weather_stations_df = weather_stations_df[weather_stations_df['WxName'].notna()] # filter those that have station name (aka. station id)


############## step 2: doulbe confirm the weather data is correct
# error when weather_metrics_df exists duplicated ID
if weather_metrics_df.shape[0] != len(weather_metrics_df['ID'].unique()):
    error_message = "[ERROR] weather_metrics_df exists duplicated ID."
    print(error_message)
    raise RuntimeError(error_message)
# error when ID exists in weather_metrics_df but not exists in weather_stations_df
metric_yes_station_no_df = weather_metrics_df[~weather_metrics_df['ID'].isin(weather_stations_df['ID'])]
if metric_yes_station_no_df.shape[0] >0:
    error_message = f"[ERROR] {metric_yes_station_no_df.shape[0]} IDs exists in weather_metrics but not exists in weather_stations."
    print(error_message)
    raise RuntimeError(error_message)


############## step 3: generate a csv that store the missing observations
original_df = weather_stations_df[~weather_stations_df['ID'].isin(weather_metrics_df['ID'])]
metric_no_station_yes_df = original_df.copy()

if metric_no_station_yes_df.shape[0] > 0:
    dot_index = weather_metric_missing_obs_path.rfind(".")
    weather_metric_missing_obs_path = f'{weather_metric_missing_obs_path[:dot_index]}_{date_range}{weather_metric_missing_obs_path[dot_index:]}'
    for column in metric_no_station_yes_df.columns:
        metric_no_station_yes_df[column] = metric_no_station_yes_df[column].fillna("-9999")
    metric_no_station_yes_df.to_csv(weather_metric_missing_obs_path, index=False)
    print(f'[INFO] There are {metric_no_station_yes_df.shape[0]} missing observations. The missing data is saved in "{weather_metric_missing_obs_path}", please treat it as a new dataset and run step4.1 and step4.2.')
else:
    print('[INFO] No missing observations. Nothing need to do.')
