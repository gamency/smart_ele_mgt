# utils/config_utils.py
from models import SystemConfig

def get_cold_water_price():
    """获取冷水单价"""
    config = SystemConfig.query.filter_by(config_key='cold_water_price').first()
    return float(config.config_value) if config else 4.0

def get_hot_water_price():
    """获取热水单价"""
    config = SystemConfig.query.filter_by(config_key='hot_water_price').first()
    return float(config.config_value) if config else 5.0