import re
from models import Room

def normalize_reading(raw_text, meter_type):
    """
    从OCR原始文本中提取并规整读数
    返回 (reading, error_msg)
    """
    # 提取数字和小数点
    digits = ''.join([c for c in raw_text if c.isdigit() or c == '.'])
    if not digits:
        return None, "未识别到数字"

    # 处理小数点
    if '.' in digits:
        parts = digits.split('.')
        if len(parts) == 2:
            integer = parts[0] or '0'
            decimal = (parts[1] + '00')[:2]  # 保留两位小数
            reading = float(f"{integer}.{decimal}")
        else:
            # 多个小数点，取前7位
            reading = float(digits[:7])
    else:
        # 无小数点
        if meter_type == 'mechanical':
            # 机械表：最后一位为小数
            if len(digits) >= 2:
                reading = float(digits[:-1] + '.' + digits[-1])
            else:
                reading = float(digits)
        else:
            # 数码表：直接转为整数
            reading = float(digits)

    return reading, None

def validate_reading(reading, room_id, read_date):
    """
    校验读数：位数、与上月对比
    返回 (validated_reading, error_msg)
    """
    room = Room.query.get(room_id)
    if not room:
        return None, "房间不存在"

    # 位数校验（机械表5~6位含小数，数码表6~7位含小数）
    str_val = f"{reading:.2f}"
    digit_len = len(str_val.replace('.', ''))
    if room.meter_type == 'mechanical':
        if not (5 <= digit_len <= 6):
            return None, f"机械表位数应为5~6位，当前{digit_len}位"
    else:
        if not (6 <= digit_len <= 7):
            return None, f"数码表位数应为6~7位，当前{digit_len}位"

    # 与上月读数对比
    if room.last_reading is not None:
        diff = reading - room.last_reading
        if diff < 0:
            return None, f"读数小于上月（{room.last_reading}），可能反转或错读"
        if room.last_reading > 0:
            ratio = diff / room.last_reading
            if ratio > 3:
                return None, f"用电量突增{ratio:.1f}倍，请确认"
            if ratio < 0.2 and diff > 0:
                return None, f"用电量突降{ratio:.1f}倍，请确认"

    return reading, None