# utils/config_utils.py
from models import SystemConfig

def get_cold_water_price():
    """获取冷水单价"""
    config = SystemConfig.query.filter_by(config_key='cold_water_price').first()
    return float(config.config_value) if config else 4.0

# def get_hot_water_price():
#     """获取热水单价"""
#     config = SystemConfig.query.filter_by(config_key='hot_water_price').first()
#     return float(config.config_value) if config else 5.0

# utils/config_utils.py
# from models import SystemConfig

# def get_cold_water_price():
#     """获取冷水单价"""
#     config = SystemConfig.query.filter_by(config_key='cold_water_price').first()
#     return float(config.config_value) if config else 4.0

# def get_hot_water_price():
#     """获取热水单价（如果启用统一模式，返回冷水单价）"""
#     # 检查是否启用统一模式
#     unified = SystemConfig.query.filter_by(config_key='water_unified_mode').first()
#     if unified and unified.config_value == 'true':
#         # 统一模式：热水单价 = 冷水单价
#         return get_cold_water_price()
    
#     # 正常模式：使用独立热水单价
#     config = SystemConfig.query.filter_by(config_key='hot_water_price').first()
#     return float(config.config_value) if config else 5.0

# def is_water_unified_mode():
#     """判断是否启用统一水价模式"""
#     config = SystemConfig.query.filter_by(config_key='water_unified_mode').first()
#     return config and config.config_value == 'true'

# def set_water_unified_mode(enabled):
#     """设置水费统一模式"""
#     config = SystemConfig.query.filter_by(config_key='water_unified_mode').first()
#     if config:
#         config.config_value = 'true' if enabled else 'false'
#     else:
#         config = SystemConfig(
#             config_key='water_unified_mode',
#             config_value='true' if enabled else 'false',
#             description='水费统一按冷水价格收取'
#         )
#         from models import db
#         db.session.add(config)
#     from models import db
#     db.session.commit()



def get_hot_water_price():
    """获取热水单价（系统配置的原始值）"""
    config = SystemConfig.query.filter_by(config_key='hot_water_price').first()
    return float(config.config_value) if config else 5.0

def get_water_global_mode():
    """获取全局水费计费模式"""
    config = SystemConfig.query.filter_by(config_key='water_global_mode').first()
    if config and config.config_value in ['unified', 'separate']:
        return config.config_value
    return 'unified'  # 默认统一冷水价

def set_water_global_mode(mode):
    """设置全局水费计费模式"""
    if mode not in ['unified', 'separate']:
        raise ValueError('mode 必须是 unified 或 separate')
    config = SystemConfig.query.filter_by(config_key='water_global_mode').first()
    if config:
        config.config_value = mode
    else:
        config = SystemConfig(
            config_key='water_global_mode',
            config_value=mode,
            description='水费全局计费模式：unified=统一冷水价, separate=冷热水分开'
        )
        from models import db
        db.session.add(config)
    from models import db
    db.session.commit()

def get_room_water_mode(room):
    """
    获取房间实际使用的水费模式
    优先使用房间独立设置，没有则使用全局设置
    """
    if room and room.water_mode and room.water_mode != 'default':
        # 房间有独立设置
        return room.water_mode
    # 使用全局设置
    return get_water_global_mode()

# utils/config_utils.py - 必须有这个函数
def get_effective_water_prices(room):
    """
    获取房间实际使用的水费价格
    返回: (cold_price, hot_price, mode)
    """
    cold_price = get_cold_water_price()
    hot_price = get_hot_water_price()
    
    # 如果房间有独立设置且不是 default
    if room and room.water_mode and room.water_mode != 'default':
        if room.water_mode == 'unified':
            return cold_price, cold_price, 'unified'
        else:
            return cold_price, hot_price, 'separate'
    
    # 使用全局设置
    mode = get_water_global_mode()
    if mode == 'unified':
        return cold_price, cold_price, 'unified'
    else:
        return cold_price, hot_price, 'separate'