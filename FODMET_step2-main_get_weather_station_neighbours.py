#################### Purpose #########################
'''
When we get no data for the key metrics (air_temp, wind_speed, fwi_noon), 
we need to find data from the weather station's neighbours.

'''



# import libraries
from FODMET_config_settings import Settings
from FODMET_niwa_fwsys import FWSYS
from FODMET_utils import Util
import time
import sys
import logging

# instance class
config_path = 'FODMET_config.ini'
config_manager = Settings(config_path)
settings = config_manager.get_config()
util = Util()
fwsys = FWSYS(settings, util)


# set logging format
log_path = settings.get('Log', 'weather_station_neighbours_log_path')
logging.basicConfig(
    filename = log_path,
    level=logging.INFO,
    # format='%(asctime)s - %(levelname)s - %(message)s'
    format='%(asctime)s - %(message)s'
)
# clear log content
with open(log_path, 'w'):
    pass

# execute
log_info = '[INFO] Process weather station neighbours. It may take about 4 minutes.\n'
print(log_info)
logging.info(log_info)

start_time = time.time()
weather_station_neighbours_dict = fwsys.get_weather_station_neighbours()
end_time = time.time()


# save dict data
file_path = settings.get('Data', 'weather_station_neighbours_path')
util.save_dict_to_json(file_path, weather_station_neighbours_dict)
log_info = f'\n\n[INFO] weather station neighbours data saved in {file_path}'
print(log_info)
logging.info(log_info)

log_info = f'\n\n[INFO] Program runs {int((end_time-start_time)/60)} minutes.'
print(log_info)
logging.info(log_info)

print('[INFO] The station neighbours is saved into a file. Please proceed to the next step.')


