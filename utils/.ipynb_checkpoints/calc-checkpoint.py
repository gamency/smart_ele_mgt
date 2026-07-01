from datetime import datetime, timedelta
from models import db, MeterReading, DailyStat, MeterPoint, MeterChange, Room, PowerCompanyDaily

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
    """获取某天之前最近的有效读数"""
    for i in range(1, 30):
        d = reading_date - timedelta(days=i)
        readings = get_readings_for_date(room_id, d)
        if readings:
            max_pt = max(readings.keys())
            return d, max_pt, readings[max_pt]
    return None, None, None

def get_first_valid_after(room_id, reading_date):
    """获取某天之后最近的有效读数"""
    for i in range(1, 30):
        d = reading_date + timedelta(days=i)
        readings = get_readings_for_date(room_id, d)
        if readings:
            min_pt = min(readings.keys())
            return d, min_pt, readings[min_pt]
    return None, None, None

def get_cross_period_usage(room_id, start_date, end_date):
    """
    计算跨期实际用电：查询周期内最早有效读数 → 最晚有效读数的差值
    这是最准确的用电量，不受漏抄影响
    返回: (cross_kwh, first_reading_info, last_reading_info, days_span)
    """
    # 找最早的有效读数
    first_date, first_pt, first_val = None, None, None
    current = start_date
    while current <= end_date:
        readings = get_readings_for_date(room_id, current)
        if readings:
            min_pt = min(readings.keys())
            if first_val is None or (current == first_date and min_pt < first_pt) or current < first_date:
                first_date = current
                first_pt = min_pt
                first_val = readings[min_pt]
        current += timedelta(days=1)

    # 如果周期内没有读数，往前找
    if first_val is None:
        first_date, first_pt, first_val = get_last_valid_before(room_id, start_date)

    # 找最晚的有效读数
    last_date, last_pt, last_val = None, None, None
    current = end_date
    while current >= start_date:
        readings = get_readings_for_date(room_id, current)
        if readings:
            max_pt = max(readings.keys())
            if last_val is None or (current == last_date and max_pt > last_pt) or current > last_date:
                last_date = current
                last_pt = max_pt
                last_val = readings[max_pt]
        current -= timedelta(days=1)

    # 如果周期内没有读数，往后找
    if last_val is None:
        last_date, last_pt, last_val = get_first_valid_after(room_id, end_date)

    if first_val is not None and last_val is not None and first_val is not None:
        cross_kwh = round(last_val - first_val, 2)
        days_span = (last_date - first_date).days + 1 if last_date and first_date else 0

        first_info = {
            'date': first_date,
            'point': MeterPoint.query.get(first_pt).point_name if first_pt else '',
            'value': first_val
        }
        last_info = {
            'date': last_date,
            'point': MeterPoint.query.get(last_pt).point_name if last_pt else '',
            'value': last_val
        }
        return cross_kwh, first_info, last_info, days_span

    return 0, None, None, 0

def calculate_day_total(room_id, reading_date):
    """计算单日总电量（含合并推算）"""
    readings = get_readings_for_date(room_id, reading_date)

    if not readings:
        return estimate_cross_day(room_id, reading_date)
    
    # ===== 修复：单点读数日无法算区间差，走保守推算 =====
    if len(readings) == 1:
        single_point_id = list(readings.keys())[0]
        single_value = readings[single_point_id]
        
        prev_date, prev_pt, prev_val = get_last_valid_before(room_id, reading_date)
        next_date, next_pt, next_val = get_first_valid_after(room_id, reading_date)
        
        cross_diff = 0
        if prev_val is not None and next_val is not None:
            days_between = (next_date - prev_date).days + 1
            if days_between > 0:
                cross_diff = round((next_val - prev_val) / days_between, 2)
        
        recent_max = 0
        for i in range(1, 8):
            d = reading_date - timedelta(days=i)
            stat = DailyStat.query.filter_by(room_id=room_id, stat_date=d).first()
            if stat and stat.status == 'complete':
                if stat.total_kwh > recent_max:
                    recent_max = stat.total_kwh
        
        estimated = max(cross_diff, recent_max, 0)
        
        note = f"单点读数(点{single_point_id})={single_value}，跨日差{cross_diff}，近7天最大{recent_max}，保守估算{estimated}"
        return estimated, 0, estimated, note, 'missing'
    # =====================================================
    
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

    if len(readings) == 7:
        status = 'complete'
    else:
        status = 'partial'

    return round(total, 2), round(exact, 2), round(estimated, 2), note_str, status
    
def estimate_cross_day(room_id, reading_date):
    """整天漏抄的保守推算"""
    prev_date, prev_pt, prev_val = get_last_valid_before(room_id, reading_date)
    next_date, next_pt, next_val = get_first_valid_after(room_id, reading_date)

    cross_diff = 0
    if prev_val is not None and next_val is not None:
        days_between = (next_date - prev_date).days + 1
        if days_between > 0:
            cross_diff = round((next_val - prev_val) / days_between, 2)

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
    """获取累计起点"""
    room = Room.query.get(room_id)

    change = MeterChange.query.filter(
        MeterChange.room_id == room_id,
        MeterChange.change_date <= reading_date
    ).order_by(MeterChange.change_date.desc()).first()

    if change:
        change_day_readings = get_readings_for_date(room_id, change.change_date)
        if change_day_readings:
            max_pt = max(change_day_readings.keys())
            return change_day_readings[max_pt]
        return change.new_initial_reading

    prev_stats = DailyStat.query.filter(
        DailyStat.room_id == room_id,
        DailyStat.stat_date < reading_date
    ).order_by(DailyStat.stat_date.desc()).first()

    if prev_stats:
        return prev_stats.cumulative_kwh

    return room.initial_reading

def recalculate_from_date(room_id, from_date):
    """从某日期开始逐日重算"""
    room = Room.query.get(room_id)
    end_date = datetime.now().date()
    current = from_date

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
    """获取周期汇总（含跨期实际用电）"""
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

    # 计算跨期实际用电
    cross_kwh, first_info, last_info, days_span = get_cross_period_usage(room_id, start_date, end_date)

    return {
        'total_kwh': round(total_kwh, 2),
        'exact_kwh': round(exact_kwh, 2),
        'estimated_kwh': round(estimated_kwh, 2),
        'total_cost': round(total_cost, 2),
        'valid_days': valid_days,
        'all_days': all_days,
        'cross_kwh': cross_kwh,
        'first_info': first_info,
        'last_info': last_info,
        'days_span': days_span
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
    """获取整栋某日总用电（含估算）"""
    rooms = Room.query.filter_by(status='active').all()
    total = 0
    for r in rooms:
        stat = DailyStat.query.filter_by(room_id=r.id, stat_date=date).first()
        if stat:
            total += stat.total_kwh
    return round(total, 2)

# ==================== 新增：获取整栋某日精确读数合计（不含估算）====================
def get_building_exact_daily_total(date):
    """获取整栋某日精确读数合计（仅exact_kwh，不含估算）"""
    rooms = Room.query.filter_by(status='active').all()
    total = 0
    for r in rooms:
        stat = DailyStat.query.filter_by(room_id=r.id, stat_date=date).first()
        if stat:
            total += stat.exact_kwh
    return round(total, 2)

def get_building_cross_usage(start_date, end_date):
    """获取整栋跨期实际用电（各户跨期之和）"""
    rooms = Room.query.filter_by(status='active').all()
    total_cross = 0
    room_cross_list = []

    for r in rooms:
        cross_kwh, first_info, last_info, days_span = get_cross_period_usage(r.id, start_date, end_date)
        total_cross += cross_kwh
        room_cross_list.append({
            'room': r,
            'cross_kwh': cross_kwh,
            'first_info': first_info,
            'last_info': last_info
        })

    return round(total_cross, 2), room_cross_list

# ==================== 新增：逐日对账核心逻辑 ====================
def get_daily_reconciliation(start_date, end_date, threshold_pct=5.0):
    """
    获取逐日对账数据
    返回每天的：供电局数据、系统精确合计、偏差、状态
    """
    result = []
    current = start_date
    
    while current <= end_date:
        # 1. 查供电局数据
        pc_daily = PowerCompanyDaily.query.filter_by(record_date=current).first()
        pc_kwh = pc_daily.total_kwh if pc_daily else None
        
        # 2. 查系统精确读数合计（不含估算）
        exact_kwh = get_building_exact_daily_total(current)
        
        # 3. 查系统总合计（含估算，用于参考）
        total_kwh = get_building_daily_total(current)
        
        # 4. 计算偏差
        if pc_kwh is not None and exact_kwh is not None:
            diff = round(exact_kwh - pc_kwh, 2)
            diff_pct = round(diff / pc_kwh * 100, 2) if pc_kwh else 0
            
            if exact_kwh < pc_kwh:
                status = 'danger'      # 精确读数 < 供电局，可能漏抄
            elif diff_pct > threshold_pct:
                status = 'warning'     # 精确读数 > 供电局太多，可能多算
            else:
                status = 'normal'
        else:
            diff = None
            diff_pct = None
            status = 'missing' if pc_kwh is None else 'system_missing'
        
        result.append({
            'date': current,
            'date_str': current.strftime('%m-%d'),
            'pc_kwh': pc_kwh,
            'exact_kwh': exact_kwh if exact_kwh > 0 else None,
            'total_kwh': total_kwh if total_kwh > 0 else None,
            'diff': diff,
            'diff_pct': diff_pct,
            'status': status,
            'has_pc_data': pc_kwh is not None,
            'has_system_data': exact_kwh > 0
        })
        
        current += timedelta(days=1)
    
    return result

def get_reconciliation_summary(start_date, end_date, threshold_pct=5.0):
    """获取对账汇总统计"""
    daily_data = get_daily_reconciliation(start_date, end_date, threshold_pct)
    
    # 只统计有供电局数据的天数
    valid_days = [d for d in daily_data if d['has_pc_data'] and d['has_system_data']]
    
    if not valid_days:
        return {
            'pc_total': 0,
            'exact_total': 0,
            'total_total': 0,
            'diff_total': 0,
            'diff_pct': 0,
            'normal_days': 0,
            'warning_days': 0,
            'danger_days': 0,
            'missing_days': 0,
            'total_days': len(daily_data),
            'valid_days': 0
        }
    
    pc_total = sum(d['pc_kwh'] for d in valid_days)
    exact_total = sum(d['exact_kwh'] for d in valid_days)
    total_total = sum(d['total_kwh'] for d in valid_days if d['total_kwh'])
    diff_total = round(exact_total - pc_total, 2)
    diff_pct = round(diff_total / pc_total * 100, 2) if pc_total else 0
    
    normal_days = len([d for d in valid_days if d['status'] == 'normal'])
    warning_days = len([d for d in valid_days if d['status'] == 'warning'])
    danger_days = len([d for d in valid_days if d['status'] == 'danger'])
    missing_days = len([d for d in daily_data if d['status'] == 'missing'])
    
    return {
        'pc_total': round(pc_total, 2),
        'exact_total': round(exact_total, 2),
        'total_total': round(total_total, 2),
        'diff_total': diff_total,
        'diff_pct': diff_pct,
        'normal_days': normal_days,
        'warning_days': warning_days,
        'danger_days': danger_days,
        'missing_days': missing_days,
        'total_days': len(daily_data),
        'valid_days': len(valid_days)
    }