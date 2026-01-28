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
suitable_weather_station_file_path = settings.get('Data', 'suitable_weather_station_file_path')
fenz_dataset_path = settings.get('FOD', 'fenz_dataset_path')
suitable_weather_station_missing_obs_path = settings.get('Temp', 'suitable_weather_station_missing_obs_path')


# get date range. We only retrieve data whtin this period
tmp = date_range.split('~')
start_date_str = tmp[0]
end_date_str = tmp[1]
start_date = pd.to_datetime(start_date_str)
end_date = pd.to_datetime(end_date_str)


############## Step 1: read csv file
# suitable_weather_station
dot_index = suitable_weather_station_file_path.rfind(".")
suitable_weather_station_file_path = f'{suitable_weather_station_file_path[:dot_index]}_{date_range}{suitable_weather_station_file_path[dot_index:]}'
weather_df = pd.read_csv(suitable_weather_station_file_path, usecols=["ID"])
# FENZ
fenz_df = pd.read_csv(fenz_dataset_path, usecols=['ID', 'Lat', 'Lon', 'Year', 'Month', 'Day', 'Time', 'LandCvr'], dtype={'Time': str, 'LandCvr':str})
fenz_df['Date'] = pd.to_datetime(fenz_df[['Year', 'Month', 'Day']])
fenz_df = fenz_df[(fenz_df['Date'] >= start_date) & (fenz_df['Date'] <= end_date)]


############## step 2: doulbe confirm the weather data is correct
# error when weather_df exists duplicated ID
if weather_df.shape[0] != len(weather_df['ID'].unique()):
    error_message = "[ERROR] weather_df exists duplicated ID."
    print(error_message)
    raise RuntimeError(error_message)
# error when ID exists in weather_df but not exists in fenz_df
weather_yes_fenz_no_df = weather_df[~weather_df['ID'].isin(fenz_df['ID'])]
if weather_yes_fenz_no_df.shape[0] >0:
    error_message = f"[ERROR] {weather_yes_fenz_no_df.shape[0]} IDs exists in weather_df but not exists in fenz_df. They are {weather_yes_fenz_no_df['ID'].to_list()}"
    print(error_message)
    raise RuntimeError(error_message)


############## step 3: generate a csv that store the missing observations
original_df = fenz_df[~fenz_df['ID'].isin(weather_df['ID'])]
weather_no_fenz_yes_df = original_df.copy()

if weather_no_fenz_yes_df.shape[0] > 0:
    dot_index = suitable_weather_station_missing_obs_path.rfind(".")
    suitable_weather_station_missing_obs_path = f'{suitable_weather_station_missing_obs_path[:dot_index]}_{date_range}{suitable_weather_station_missing_obs_path[dot_index:]}'
    for column in weather_no_fenz_yes_df.columns:
        weather_no_fenz_yes_df[column] = weather_no_fenz_yes_df[column].fillna("-9999")
    weather_no_fenz_yes_df.to_csv(suitable_weather_station_missing_obs_path, index=False)
    print(f'[INFO] There are {weather_no_fenz_yes_df.shape[0]} missing observations. The missing data is saved in "{suitable_weather_station_missing_obs_path}", please treat it as a new dataset and run step3.1 and step3.2.')
else:
    print('[INFO] No missing observations. Nothing need to do.')
