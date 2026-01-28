#################### Purpose #########################
'''
Before we retrieve weather data, we need to do some preparation.

'''

# import libraries
from FODMET_config_settings import Settings

# instance class
config_path = 'FODMET_config.ini'
config_manager = Settings(config_path)
settings = config_manager.get_config()


print()
soi_file_path = settings.get('Data', 'soi_file_path')
print(f'[Prepare-1] Please make sure the soi data is updated. Please visit Australia Bureau of Meteorology website (http://www.bom.gov.au/climate/enso/soi/) to confirm whether the latest data is already in "{soi_file_path}"')

print()
landconver_to_fuelclass_path = settings.get('Data', 'fuel_file_path')
print(f'[Prepare-2] Please contact the person working with you to make sure the landcover-fuelclass data is updated. This file is in "{landconver_to_fuelclass_path}"')

print()
weather_zone_shapefile_path = settings.get('Data', 'weather_shapefile_path')
print(f'[Prepare-3] Please contact the person working with you to make sure the FENZ weather zone station shapefile data is updated. The file is in "{weather_zone_shapefile_path}". You need to replace the whole directory with the new directory.')

print()
fenz_dataset_path = settings.get('FOD', 'fenz_dataset_path')
fenz_point_shp_path = settings.get('FOD', 'fenz_point_shp_path')
fenz_polygon_shp_path = settings.get('FOD', 'fenz_polygon_shp_path')
print(f'[Prepare-4] Please make sure the FOD data is in the right place. The csv file is in "{fenz_dataset_path}", the shapefile is in "{fenz_point_shp_path}" and "{fenz_polygon_shp_path}".')

print()
print('[INFO] The preparation is done. Please proceed to the next step.')