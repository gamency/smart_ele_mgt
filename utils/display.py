# utils/display.py
def display_floor(floor):
    """统一将楼层数字转换为显示名称"""
    if floor == 0:
        return '公共区域'
    elif floor == 999:
        return '顶楼设备间'
    else:
        return f'{floor}层'

def display_floor_short(floor):
    """简短版楼层显示"""
    if floor == 0:
        return '公共'
    elif floor == 999:
        return '设备间'
    else:
        return f'{floor}F'