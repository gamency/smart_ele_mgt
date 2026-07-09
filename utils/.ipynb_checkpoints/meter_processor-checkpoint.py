import re
from models import Room

def normalize_reading(raw_text, meter_type):
    """
    从OCR原始文本中提取并规整读数
    返回 (reading, error_msg)
    """
    # 1. 提取所有数字和小数点
    digits = ''.join([c for c in raw_text if c.isdigit() or c == '.'])
    if not digits:
        return None, "未识别到数字"

    # 2. 尝试提取最长连续数字串（忽略小数点）
    # 例如 "123.45" 提取 "12345"，但我们要保留小数点
    # 更稳健：提取所有数字，然后根据小数点位置插入
    # 先提取纯数字串（忽略小数点）
    numbers = ''.join([c for c in raw_text if c.isdigit()])
    if not numbers:
        return None, "未识别到数字"

    # 3. 尝试定位小数点
    # 如果 digits 中包含小数点，使用它作为小数点的位置
    if '.' in digits:
        # 找到第一个小数点位置
        dot_index = digits.index('.')
        # 但可能有多余小数点，我们只保留第一个
        int_part = numbers[:dot_index] if dot_index < len(numbers) else numbers
        dec_part = numbers[dot_index:] if dot_index < len(numbers) else ''
        # 如果整数部分为空，补0
        if not int_part:
            int_part = '0'
        # 小数部分保留两位
        dec_part = (dec_part + '00')[:2]
        reading = float(f"{int_part}.{dec_part}")
    else:
        # 没有小数点，根据表型判断
        if meter_type == 'mechanical':
            # 机械表：最后一位为小数
            if len(numbers) >= 2:
                int_part = numbers[:-1]
                dec_part = numbers[-1]
                reading = float(f"{int_part}.{dec_part}")
            else:
                reading = float(numbers)
        else:
            # 数码表：直接转为整数
            reading = float(numbers)

    return reading, None


def validate_reading(reading, room_id, read_date):
    """
    校验读数：位数、与上月对比，但容错性更高
    """
    room = Room.query.get(room_id)
    if not room:
        return None, "房间不存在"

    str_val = f"{reading:.2f}"
    digit_len = len(str_val.replace('.', ''))
    # 位数校验改为警告，不直接报错
    if room.meter_type == 'mechanical':
        if not (5 <= digit_len <= 6):
            # 不直接返回错误，仅标记警告，让用户复核
            return reading, f"机械表位数应为5~6位，当前{digit_len}位（请确认）"
    else:
        if not (6 <= digit_len <= 7):
            return reading, f"数码表位数应为6~7位，当前{digit_len}位（请确认）"

    # 与上月对比，若差异过大也仅警告
    if room.last_reading is not None:
        diff = reading - room.last_reading
        if diff < 0:
            return reading, f"读数小于上月（{room.last_reading}），请确认"
        if room.last_reading > 0:
            ratio = diff / room.last_reading
            if ratio > 3:
                return reading, f"用电量突增{ratio:.1f}倍，请确认"
            if ratio < 0.2 and diff > 0:
                return reading, f"用电量突降{ratio:.1f}倍，请确认"

    return reading, None