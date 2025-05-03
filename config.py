# config.py
import os

class BaseConfig:
    SECRET_KEY = os.getenv('SECRET_KEY', 'muda_essa_senha')
    # outras configs comuns

class DevelopmentConfig(BaseConfig):
    DEBUG = True

class ProductionConfig(BaseConfig):
    DEBUG = False
    TESTING = False
    # opções de performance, ex: compressão, timeouts etc.
