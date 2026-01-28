import configparser

class Settings:
    '''
    configuration info
    '''
    def __init__(self, config_file):
        self.config_file = config_file
        self.config = self.read_config()

    def read_config(self):
        config = configparser.ConfigParser()
        config.read(self.config_file)
        return config

    def get_config(self):
        return self.config