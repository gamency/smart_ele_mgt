from datetime import datetime, timedelta
from models import db, MeterReading, DailyStat, MeterPoint, MeterChange, Room

POINT_SEQUENCE = [(1,2,'00:00~10:00'), (2,3,'10:00~12:00'), 
                  (3,4,'12:00~15:00'), (4,5,'15:00~18:00'),
                  (5,6,'18:00~21:00'), (6,7,'21:00~24:00')]

def get_readings_for_date(room_id, reading_date):
    """获取某房间某天的所有读数，返回 {point_id: value}"""
    rows = MeterReading.query.filter_by(
        room_id=room_id, 
        reading_date=reading_date
    ).all()
    return {r.point_id: r.reading_value for r in rows}

def get_last_valid_before(room_id, reading_date):
    """获取某天之前最近的有效读数（用于跨日推算）"""
    for i in range(1, 30):
        d = reading_date - timedelta(days=i)
        readings = get_readings_for_date(room_id, d)
        if 7 in readings:
            return d, readings[7]
    return None, None

def get_first_valid_after(room_id, reading_date):
    """获取某天之后最近的有效读数"""
    for i in range(1, 30):
        d = reading_date + timedelta(days=i)
        readings = get_readings_for_date(room_id, d)
        if 1 in readings:
            return d, readings[1]
    return None, None

def calculate_day_total(room_id, reading_date):
    """
    计算单日总电量（含合并推算）
    返回: (total_kwh, exact_kwh, estimated_kwh, estimation_note, status)
    """
    readings = get_readings_for_date(room_id, reading_date)

    if not readings:
        return estimate_cross_day(room_id, reading_date)

    points_sorted = sorted(readings.keys())
    total = 0.0
    exact = 0.0
    estimated = 0.0
    notes = []

    i = 0
    while i < len(points_sorted) - 1:
        start = points_sorted[i]
        end = points_sorted[i+1]
        gap = end - start

        if gap == 1:
            val = round(readings[end] - readings[start], 2)
            total += val
            exact += val
        else:
            val = round(readings[end] - readings[start], 2)
            total += val
            estimated += val
            missing_names = []
            for pid in range(start+1, end):
                mp = MeterPoint.query.get(pid)
                if mp:
                    missing_names.append(mp.point_name)
            notes.append(f"{start}~{end}合并(缺{','.join(missing_names)})")
        i += 1

    note_str = '；'.join(notes) if notes else '精确'

    # 判断状态
    if len(readings) == 7:
        status = 'complete'
    else:
        status = 'partial'

    return round(total, 2), round(exact, 2), round(estimated, 2), note_str, status

def estimate_cross_day(room_id, reading_date):
    """
    整天漏抄的保守推算：宁多勿少
    取 max(跨日差值, 近7天完整日最大值)
    """
    prev_date, prev_val = get_last_valid_before(room_id, reading_date)
    next_date, next_val = get_first_valid_after(room_id, reading_date)

    cross_diff = 0
    if prev_val is not None and next_val is not None:
        cross_diff = round(next_val - prev_val, 2)

    # 近7天完整日最大值
    recent_max = 0
    for i in range(1, 8):
        d = reading_date - timedelta(days=i)
        stat = DailyStat.query.filter_by(room_id=room_id, stat_date=d).first()
        if stat and stat.status == 'complete':
            if stat.total_kwh > recent_max:
                recent_max = stat.total_kwh

    estimated = max(cross_diff, recent_max, 0)

    note = f"全日漏抄，跨日差{cross_diff}，近7天最大{recent_max}，取高值{estimated}"
    return estimated, 0, estimated, note, 'missing'

def get_cumulative_start(room_id, reading_date):
    """获取某日期累计计算的起点值"""
    room = Room.query.get(room_id)

    # 找该日期之前最近的换表记录
    change = MeterChange.query.filter(
        MeterChange.room_id == room_id,
        MeterChange.change_date <= reading_date
    ).order_by(MeterChange.change_date.desc()).first()

    if change:
        # 从换表日起，累计从new_initial_reading开始
        # 需要找换表日那天的24:00读数作为起点
        change_day_readings = get_readings_for_date(room_id, change.change_date)
        if 7 in change_day_readings:
            return change_day_readings[7]
        return change.new_initial_reading

    # 没有换表，从初始底数开始
    # 找reading_date之前所有日期的日总，累加
    prev_stats = DailyStat.query.filter(
        DailyStat.room_id == room_id,
        DailyStat.stat_date < reading_date
    ).order_by(DailyStat.stat_date.desc()).first()

    if prev_stats:
        return prev_stats.cumulative_kwh

    return room.initial_reading

def recalculate_from_date(room_id, from_date):
    """
    从某日期开始，逐日重算该房间所有数据
    """
    room = Room.query.get(room_id)
    end_date = datetime.now().date()
    current = from_date

    # 获取累计起点
    cumulative = get_cumulative_start(room_id, from_date)

    while current <= end_date:
        total, exact, estimated, note, status = calculate_day_total(room_id, current)

        cumulative = round(cumulative + total, 2)

        stat = DailyStat.query.filter_by(room_id=room_id, stat_date=current).first()
        if not stat:
            stat = DailyStat(room_id=room_id, stat_date=current)
            db.session.add(stat)

        stat.total_kwh = total
        stat.exact_kwh = exact
        stat.estimated_kwh = estimated
        stat.total_cost = round(total * room.price_per_kwh, 2)
        stat.cumulative_kwh = cumulative
        stat.status = status
        stat.estimation_note = note

        current += timedelta(days=1)

    db.session.commit()

def get_period_stats(room_id, start_date, end_date):
    """获取周期汇总"""
    stats = DailyStat.query.filter(
        DailyStat.room_id == room_id,
        DailyStat.stat_date >= start_date,
        DailyStat.stat_date <= end_date
    ).all()

    total_kwh = sum(s.total_kwh for s in stats)
    exact_kwh = sum(s.exact_kwh for s in stats)
    estimated_kwh = sum(s.estimated_kwh for s in stats)
    total_cost = sum(s.total_cost for s in stats)
    valid_days = len([s for s in stats if s.status != 'missing'])
    all_days = (end_date - start_date).days + 1

    return {
        'total_kwh': round(total_kwh, 2),
        'exact_kwh': round(exact_kwh, 2),
        'estimated_kwh': round(estimated_kwh, 2),
        'total_cost': round(total_cost, 2),
        'valid_days': valid_days,
        'all_days': all_days
    }

def get_floor_daily_total(floor, date):
    """获取某楼层某日总用电"""
    rooms = Room.query.filter_by(floor=floor, status='active').all()
    total = 0
    for r in rooms:
        stat = DailyStat.query.filter_by(room_id=r.id, stat_date=date).first()
        if stat:
            total += stat.total_kwh
    return round(total, 2)

def get_building_daily_total(date):
    """获取整栋某日总用电"""
    rooms = Room.query.filter_by(status='active').all()
    total = 0
    for r in rooms:
        stat = DailyStat.query.filter_by(room_id=r.id, stat_date=date).first()
        if stat:
            total += stat.total_kwh
    return round(total, 2)
