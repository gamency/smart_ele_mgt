# utils/meter_processor.py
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

    # 处理多个小数点：只保留第一个小数点，移除其他
    dot_count = digits.count('.')
    if dot_count > 1:
        # 保留第一个小数点，移除后续的小数点
        parts = digits.split('.')
        digits = parts[0] + '.' + ''.join(parts[1:])
    # 如果只有一个小数点，保留
    # 如果没有小数点，根据表型处理

    # 检查是否包含小数点
    if '.' in digits:
        # 确保只有一个小数点，并且小数部分不超过两位（电表通常两位小数）
        integer_part, decimal_part = digits.split('.')
        # 如果小数部分太长，截取前两位
        decimal_part = (decimal_part + '00')[:2]
        # 如果整数部分为空，补0
        if not integer_part:
            integer_part = '0'
        reading = float(f"{integer_part}.{decimal_part}")
    else:
        # 无小数点
        if meter_type == 'mechanical':
            # 机械表：最后一位为小数
            if len(digits) >= 2:
                integer_part = digits[:-1]
                decimal_part = digits[-1]
                reading = float(f"{integer_part}.{decimal_part}")
            else:
                # 只有一位数字，当作整数
                reading = float(digits)
        else:
            # 数码表：直接转为整数（可能含小数，但如果没有小数点，视为整数）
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
    # 注意：这里以整数部分+小数部分总位数（不含小数点）为准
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