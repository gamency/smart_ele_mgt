from datetime import datetime, timedelta
from models import db, MeterReading, DailyStat, MeterPoint, MeterChange, Room, PowerCompanyDaily
from sqlalchemy import func, and_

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


# ==================== 核心：跨期实际用电的原始计算逻辑（保持不变）====================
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


# ==================== 快速版：用 cumulative_kwh 差值（数据完整时）====================
def get_cross_period_usage_fast(room_id, start_date, end_date):
    """
    优化版跨期用电：优先用 cumulative_kwh 差值，O(1)查询
    如果数据不完整，回退到原始 get_cross_period_usage

    原理: cumulative_kwh 是累计值，跨期用电 = 结束日累计 - 开始日前累计
    """
    # 找周期开始前一天的最后累计
    before_stat = DailyStat.query.filter(
        DailyStat.room_id == room_id,
        DailyStat.stat_date < start_date
    ).order_by(DailyStat.stat_date.desc()).first()

    # 找周期最后一天的累计
    end_stat = DailyStat.query.filter_by(
        room_id=room_id, stat_date=end_date
    ).first()

    if before_stat and end_stat:
        cross_kwh = round(end_stat.cumulative_kwh - before_stat.cumulative_kwh, 2)

        # 获取首尾读数信息（用于展示）
        first_reading = MeterReading.query.filter_by(
            room_id=room_id, reading_date=before_stat.stat_date
        ).order_by(MeterReading.point_id.desc()).first()

        last_reading = MeterReading.query.filter_by(
            room_id=room_id, reading_date=end_date
        ).order_by(MeterReading.point_id.desc()).first()

        first_info = {
            'date': before_stat.stat_date,
            'point': MeterPoint.query.get(first_reading.point_id).point_name if first_reading else '—',
            'value': first_reading.reading_value if first_reading else before_stat.cumulative_kwh
        } if first_reading else {
            'date': before_stat.stat_date,
            'point': '—',
            'value': before_stat.cumulative_kwh
        }

        last_info = {
            'date': end_date,
            'point': MeterPoint.query.get(last_reading.point_id).point_name if last_reading else '—',
            'value': last_reading.reading_value if last_reading else end_stat.cumulative_kwh
        } if last_reading else {
            'date': end_date,
            'point': '—',
            'value': end_stat.cumulative_kwh
        }

        days_span = (end_date - start_date).days + 1
        return cross_kwh, first_info, last_info, days_span

    # 兜底：走原始方法（数据不完整时）
    return get_cross_period_usage(room_id, start_date, end_date)


# ==================== 批量优化版：用批量查询减少N+1，但计算逻辑不变 ====================
def get_cross_period_usage_bulk(room_ids, start_date, end_date):
    """
    批量计算多个房间的跨期实际用电
    计算逻辑和 get_cross_period_usage 完全一致，但用批量查询减少数据库往返
    """
    # 1. 批量获取日期范围内的所有读数
    all_readings = MeterReading.query.filter(
        MeterReading.room_id.in_(room_ids),
        MeterReading.reading_date >= start_date - timedelta(days=30),
        MeterReading.reading_date <= end_date + timedelta(days=30)
    ).all()

    # 按房间和日期组织
    readings_by_room = {}
    for r in all_readings:
        if r.room_id not in readings_by_room:
            readings_by_room[r.room_id] = {}
        if r.reading_date not in readings_by_room[r.room_id]:
            readings_by_room[r.room_id][r.reading_date] = {}
        readings_by_room[r.room_id][r.reading_date][r.point_id] = r.reading_value

    # 2. 批量获取所有点位名称
    all_points = MeterPoint.query.all()
    point_names = {p.id: p.point_name for p in all_points}

    # 3. 对每个房间执行原始逻辑（但用内存数据，不再查数据库）
    results = {}
    for room_id in room_ids:
        room_readings = readings_by_room.get(room_id, {})

        # 找最早读数（周期内）
        first_date, first_pt, first_val = None, None, None
        current = start_date
        while current <= end_date:
            readings = room_readings.get(current, {})
            if readings:
                min_pt = min(readings.keys())
                if first_val is None or (current == first_date and min_pt < first_pt) or current < first_date:
                    first_date = current
                    first_pt = min_pt
                    first_val = readings[min_pt]
            current += timedelta(days=1)

        # 往前找
        if first_val is None:
            for i in range(1, 30):
                d = start_date - timedelta(days=i)
                readings = room_readings.get(d, {})
                if readings:
                    max_pt = max(readings.keys())
                    first_date, first_pt, first_val = d, max_pt, readings[max_pt]
                    break

        # 找最晚读数（周期内）
        last_date, last_pt, last_val = None, None, None
        current = end_date
        while current >= start_date:
            readings = room_readings.get(current, {})
            if readings:
                max_pt = max(readings.keys())
                if last_val is None or (current == last_date and max_pt > last_pt) or current > last_date:
                    last_date = current
                    last_pt = max_pt
                    last_val = readings[max_pt]
            current -= timedelta(days=1)

        # 往后找
        if last_val is None:
            for i in range(1, 30):
                d = end_date + timedelta(days=i)
                readings = room_readings.get(d, {})
                if readings:
                    min_pt = min(readings.keys())
                    last_date, last_pt, last_val = d, min_pt, readings[min_pt]
                    break

        if first_val is not None and last_val is not None:
            cross_kwh = round(last_val - first_val, 2)
            days_span = (last_date - first_date).days + 1 if last_date and first_date else 0

            first_info = {
                'date': first_date,
                'point': point_names.get(first_pt, ''),
                'value': first_val
            }
            last_info = {
                'date': last_date,
                'point': point_names.get(last_pt, ''),
                'value': last_val
            }
            results[room_id] = (cross_kwh, first_info, last_info, days_span)
        else:
            results[room_id] = (0, None, None, 0)

    return results


def calculate_day_total(room_id, reading_date):
    """计算单日总电量——有数据则精确计算，漏抄不估算"""
    readings = get_readings_for_date(room_id, reading_date)

    if not readings:
        # 全日漏抄：不估算，直接返回0
        return 0, 0, 0, "全日漏抄，无数据", 'missing'

    if len(readings) == 1:
        single_point_id = list(readings.keys())[0]
        single_value = readings[single_point_id]

        # 尝试找前一天的同点位读数，计算跨日差值（真实数据）
        prev_date, prev_pt, prev_val = get_last_valid_before(room_id, reading_date)
        cross_diff = 0
        if prev_val is not None and prev_pt == single_point_id:
            cross_diff = round(single_value - prev_val, 2)

        if cross_diff > 0:
            note = f"单点读数(点{single_point_id})={single_value}，跨日差值={cross_diff}"
            return cross_diff, cross_diff, 0, note, 'partial'
        else:
            note = f"单点读数(点{single_point_id})={single_value}，无法计算日总电量"
            return 0, 0, 0, note, 'missing'

    # 2+个读数点：计算时段差值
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
        val = round(readings[end] - readings[start], 2)

        total += val
        exact += val

        if gap > 1:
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


# ==================== 优化：增量重算，不重算已有数据 ====================
def recalculate_from_date(room_id, from_date):
    """从某日期开始逐日重算 - 强制重新计算所有日期"""
    room = Room.query.get(room_id)
    end_date = datetime.now().date()

    # 强制从 from_date 开始重新计算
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


# ==================== 批量聚合查询：用于周期总用电（日总累计）====================
def get_period_stats_bulk(room_ids, start_date, end_date):
    """批量获取多个房间的周期统计（日总累计）- 1次查询替代 N 次"""
    results = db.session.query(
        DailyStat.room_id,
        func.coalesce(func.sum(DailyStat.total_kwh), 0).label('total_kwh'),
        func.coalesce(func.sum(DailyStat.exact_kwh), 0).label('exact_kwh'),
        func.coalesce(func.sum(DailyStat.estimated_kwh), 0).label('estimated_kwh'),
        func.coalesce(func.sum(DailyStat.total_cost), 0).label('total_cost'),
        func.count(func.distinct(DailyStat.stat_date)).label('valid_days')
    ).filter(
        DailyStat.room_id.in_(room_ids),
        DailyStat.stat_date >= start_date,
        DailyStat.stat_date <= end_date
    ).group_by(DailyStat.room_id).all()

    all_days = (end_date - start_date).days + 1

    stats_map = {}
    for r in results:
        stats_map[r.room_id] = {
            'total_kwh': round(float(r.total_kwh), 2),
            'exact_kwh': round(float(r.exact_kwh), 2),
            'estimated_kwh': round(float(r.estimated_kwh), 2),
            'total_cost': round(float(r.total_cost), 2),
            'valid_days': r.valid_days,
            'all_days': all_days,
            'cross_kwh': 0,
            'first_info': None,
            'last_info': None,
            'days_span': all_days
        }

    for rid in room_ids:
        if rid not in stats_map:
            stats_map[rid] = {
                'total_kwh': 0, 'exact_kwh': 0, 'estimated_kwh': 0,
                'total_cost': 0, 'valid_days': 0, 'all_days': all_days,
                'cross_kwh': 0, 'first_info': None, 'last_info': None, 'days_span': all_days
            }

    return stats_map


def get_period_stats(room_id, start_date, end_date):
    """单房间周期统计（日总累计）- 保留兼容"""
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

    # 跨期用电单独计算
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


# ==================== 整栋统计：跨期用电和日总累计分开计算 ====================
def get_building_stats(start_date, end_date):
    """
    一次性获取整栋所有统计数据

    关键：跨期实际用电 和 周期总用电（日总累计）分开计算！
    - 跨期用电：用 get_cross_period_usage_bulk()（真实抄表走字）
    - 日总累计：用 get_period_stats_bulk()（DailyStat 累加）
    """
    rooms = Room.query.filter_by(status='active').all()
    room_ids = [r.id for r in rooms]
    room_map = {r.id: r for r in rooms}

    # 1. 批量获取日总累计（DailyStat 累加）
    period_stats = get_period_stats_bulk(room_ids, start_date, end_date)

    # 2. 批量获取跨期实际用电（真实抄表走字）- 用原始逻辑！
    cross_results = get_cross_period_usage_bulk(room_ids, start_date, end_date)

    # 3. 合并结果
    total_cross = 0
    total_system = 0
    total_exact = 0
    total_estimated = 0
    room_cross_list = []

    for rid in room_ids:
        room = room_map[rid]
        cross_kwh, first_info, last_info, days_span = cross_results[rid]

        period_stats[rid]['cross_kwh'] = cross_kwh
        period_stats[rid]['first_info'] = first_info
        period_stats[rid]['last_info'] = last_info
        period_stats[rid]['days_span'] = days_span

        total_cross += cross_kwh
        total_system += period_stats[rid]['total_kwh']
        total_exact += period_stats[rid]['exact_kwh']
        total_estimated += period_stats[rid]['estimated_kwh']

        room_cross_list.append({
            'room': room,
            'cross_kwh': cross_kwh,
            'first_info': first_info,
            'last_info': last_info
        })

    return {
        'total_system': round(total_system, 2),
        'total_exact': round(total_exact, 2),
        'total_estimated': round(total_estimated, 2),
        'total_cross': round(total_cross, 2),
        'room_stats': period_stats,
        'room_cross_list': room_cross_list,
        'room_map': room_map
    }


def get_building_cross_usage(start_date, end_date):
    """获取整栋跨期实际用电（各户跨期之和）- 保留原始逻辑"""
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


# ==================== 楼层/整栋日统计批量查询 ====================
def get_floor_daily_totals(date):
    """一次性获取所有楼层的日统计 - 1次查询"""
    results = db.session.query(
        Room.floor,
        func.coalesce(func.sum(DailyStat.total_kwh), 0).label('total')
    ).outerjoin(
        DailyStat,
        and_(Room.id == DailyStat.room_id, DailyStat.stat_date == date)
    ).filter(
        Room.status == 'active'
    ).group_by(Room.floor).all()

    return {r.floor: round(float(r.total), 2) for r in results}


def get_building_daily_total(date):
    """获取整栋某日总用电（含估算）- 1次查询"""
    result = db.session.query(
        func.coalesce(func.sum(DailyStat.total_kwh), 0)
    ).filter(DailyStat.stat_date == date).scalar()
    return round(float(result or 0), 2)


def get_building_exact_daily_total(date):
    """获取整栋某日精确读数合计（仅exact_kwh，不含估算）- 1次查询"""
    result = db.session.query(
        func.coalesce(func.sum(DailyStat.exact_kwh), 0)
    ).filter(DailyStat.stat_date == date).scalar()
    return round(float(result or 0), 2)


def get_building_daily_totals_range(start_date, end_date):
    """批量获取日期范围内的每日整栋合计 - 基于 exact_kwh（真实读数）"""
    results = db.session.query(
        DailyStat.stat_date,
        func.coalesce(func.sum(DailyStat.exact_kwh), 0).label('total')
    ).filter(
        DailyStat.stat_date >= start_date,
        DailyStat.stat_date <= end_date
    ).group_by(DailyStat.stat_date).order_by(DailyStat.stat_date).all()

    return {r.stat_date: round(float(r.total), 2) for r in results}


def get_floor_daily_total(floor, date):
    """兼容旧接口"""
    result = db.session.query(
        func.coalesce(func.sum(DailyStat.total_kwh), 0)
    ).join(Room).filter(
        Room.floor == floor,
        Room.status == 'active',
        DailyStat.stat_date == date
    ).scalar()
    return round(float(result or 0), 2)


# ==================== 对账相关（已优化为批量查询）====================
def get_daily_reconciliation(start_date, end_date, threshold_pct=5.0):
    """获取逐日对账数据 - 优化版"""
    # 一次性获取所有供电局数据
    pc_data = db.session.query(PowerCompanyDaily).filter(
        PowerCompanyDaily.record_date >= start_date,
        PowerCompanyDaily.record_date <= end_date
    ).all()
    pc_map = {d.record_date: d.total_kwh for d in pc_data}

    # 一次性获取所有系统精确数据
    exact_data = db.session.query(
        DailyStat.stat_date,
        func.coalesce(func.sum(DailyStat.exact_kwh), 0).label('exact')
    ).filter(
        DailyStat.stat_date >= start_date,
        DailyStat.stat_date <= end_date
    ).group_by(DailyStat.stat_date).all()
    exact_map = {r.stat_date: round(float(r.exact), 2) for r in exact_data}

    # 一次性获取所有系统总数据
    total_data = db.session.query(
        DailyStat.stat_date,
        func.coalesce(func.sum(DailyStat.total_kwh), 0).label('total')
    ).filter(
        DailyStat.stat_date >= start_date,
        DailyStat.stat_date <= end_date
    ).group_by(DailyStat.stat_date).all()
    total_map = {r.stat_date: round(float(r.total), 2) for r in total_data}

    result = []
    current = start_date
    while current <= end_date:
        pc_kwh = pc_map.get(current)
        exact_kwh = exact_map.get(current, 0)
        total_kwh = total_map.get(current, 0)

        if pc_kwh is not None and exact_kwh > 0:
            diff = round(exact_kwh - pc_kwh, 2)
            diff_pct = round(diff / pc_kwh * 100, 2) if pc_kwh else 0

            if exact_kwh < pc_kwh:
                status = 'danger'
            elif diff_pct > threshold_pct:
                status = 'warning'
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

    valid_days = [d for d in daily_data if d['has_pc_data'] and d['has_system_data']]

    if not valid_days:
        return {
            'pc_total': 0, 'exact_total': 0, 'total_total': 0,
            'diff_total': 0, 'diff_pct': 0,
            'normal_days': 0, 'warning_days': 0, 'danger_days': 0,
            'missing_days': 0, 'total_days': len(daily_data), 'valid_days': 0
        }

    pc_total = sum(d['pc_kwh'] for d in valid_days)
    exact_total = sum(d['exact_kwh'] for d in valid_days)
    total_total = sum(d['total_kwh'] for d in valid_days if d['total_kwh'])
    diff_total = round(exact_total - pc_total, 2)
    diff_pct = round(diff_total / pc_total * 100, 2) if pc_total else 0

    return {
        'pc_total': round(pc_total, 2),
        'exact_total': round(exact_total, 2),
        'total_total': round(total_total, 2),
        'diff_total': diff_total,
        'diff_pct': diff_pct,
        'normal_days': len([d for d in valid_days if d['status'] == 'normal']),
        'warning_days': len([d for d in valid_days if d['status'] == 'warning']),
        'danger_days': len([d for d in valid_days if d['status'] == 'danger']),
        'missing_days': len([d for d in daily_data if d['status'] == 'missing']),
        'total_days': len(daily_data),
        'valid_days': len(valid_days)
    }

# # ==================== 首页对账：查询区间内数据完整性判断 ====================
# def get_homepage_reconciliation(start_date, end_date):
#     """
#     首页对账数据查询 — 核心原则：查询区间内的每一天都必须有数据

#     判断逻辑：
#     1. 查询区间内 daily 全部有数据 → 返回 daily 求和，标注"逐日合计"
#     2. 查询区间被某个 bill 完全覆盖 → 返回 bill 总数，标注"区间账单"
#     3. 查询区间内数据不完整（有缺失）→ 返回 None，提示"数据不完整"
#     4. 什么都没有 → 返回 None，提示"未录入"

#     注意：不会用部分 daily + 部分 bill 拼凑，也不会用不完整的 bill

#     返回: {
#         'power_kwh': 供电局度数 or None,
#         'source': 'daily_sum' | 'bill' | None,
#         'source_label': 人类可读来源说明,
#         'bill': PowerCompanyBill or None,
#         'daily_sum': daily 求和值,
#         'daily_valid_days': 有数据天数,
#         'daily_total_days': 区间总天数,
#         'daily_missing_days': 缺失日期列表,
#         'daily_complete': bool daily是否完整,
#         'bill_covers': bool bill是否完全覆盖查询区间,
#         'status': 'complete' | 'bill_only' | 'incomplete' | 'no_data'
#     }
#     """
#     from models import PowerCompanyBill, PowerCompanyDaily

#     total_days = (end_date - start_date).days + 1

#     # 1. 查询逐日明细
#     daily_records = PowerCompanyDaily.query.filter(
#         PowerCompanyDaily.record_date >= start_date,
#         PowerCompanyDaily.record_date <= end_date
#     ).all()

#     daily_map = {d.record_date: d.total_kwh for d in daily_records}
#     daily_sum = round(sum(daily_map.values()), 2)
#     daily_valid_days = len(daily_map)
#     daily_complete = (daily_valid_days == total_days)

#     missing_days = []
#     current = start_date
#     while current <= end_date:
#         if current not in daily_map:
#             missing_days.append(current)
#         current += timedelta(days=1)

#     # 2. 查询区间总账单 — 必须完全覆盖查询区间
#     bill = PowerCompanyBill.query.filter(
#         PowerCompanyBill.period_start <= start_date,
#         PowerCompanyBill.period_end >= end_date
#     ).first()
#     bill_covers = (bill is not None)

#     # 3. 按优先级返回
#     if daily_complete:
#         # 情况1：daily 完整覆盖查询区间 → 最优先
#         return {
#             'power_kwh': daily_sum,
#             'source': 'daily_sum',
#             'source_label': f'逐日合计（{daily_valid_days}/{total_days}天）',
#             'bill': bill,
#             'daily_sum': daily_sum,
#             'daily_valid_days': daily_valid_days,
#             'daily_total_days': total_days,
#             'daily_missing_days': [],
#             'daily_complete': True,
#             'bill_covers': bill_covers,
#             'status': 'complete'
#         }
#     elif bill_covers:
#         # 情况2：daily 不完整，但 bill 完全覆盖查询区间
#         return {
#             'power_kwh': bill.total_kwh,
#             'source': 'bill',
#             'source_label': f'区间账单（{bill.period_start} 至 {bill.period_end}）',
#             'bill': bill,
#             'daily_sum': daily_sum,
#             'daily_valid_days': daily_valid_days,
#             'daily_total_days': total_days,
#             'daily_missing_days': missing_days,
#             'daily_complete': False,
#             'bill_covers': True,
#             'status': 'bill_only'
#         }
#     elif daily_valid_days > 0 or bill:
#         # 情况3：有部分数据，但不完整 → 不显示，提示不完整
#         # 注意：这里的 bill 是不完全覆盖查询区间的，不能用
#         return {
#             'power_kwh': None,
#             'source': None,
#             'source_label': None,
#             'bill': bill,  # 可能有不覆盖的 bill，用于提示
#             'daily_sum': daily_sum,
#             'daily_valid_days': daily_valid_days,
#             'daily_total_days': total_days,
#             'daily_missing_days': missing_days,
#             'daily_complete': False,
#             'bill_covers': False,
#             'status': 'incomplete'
#         }
#     else:
#         # 情况4：什么都没有
#         return {
#             'power_kwh': None,
#             'source': None,
#             'source_label': None,
#             'bill': None,
#             'daily_sum': 0,
#             'daily_valid_days': 0,
#             'daily_total_days': total_days,
#             'daily_missing_days': missing_days,
#             'daily_complete': False,
#             'bill_covers': False,
#             'status': 'no_data'
#         }

# ==================== 首页对账：穷尽所有情况（最终版） ====================
def get_homepage_reconciliation(start_date, end_date):
    """
    首页对账数据查询 — 穷尽所有情况

    核心原则：
    1. 有 bill → 优先用 bill（最权威）
    2. 无 bill → 用 daily 求和（不管完不完整、连不连续，有数据就用）
    3. 什么都没有 → 不显示

    提示原则：
    - 有 bill：正常对账，额外提示 daily 状态
    - 无 bill + daily 不完整：显示 daily 和，但明确提示"仅供参考"
    - 无 bill + daily 完整：提示"无区间账单"

    返回: {
        'power_kwh': 供电局度数 or None,
        'source': 'bill' | 'daily' | None,
        'source_label': 人类可读来源说明,
        'bill': PowerCompanyBill or None,
        'daily_map': {date: kwh} 查询区间内的 daily 数据,
        'daily_valid_days': 有数据天数,
        'daily_total_days': 查询区间总天数,
        'daily_missing_days': 缺失日期列表,
        'daily_is_complete': bool,
        'status': 'bill_complete' | 'bill_incomplete' | 'daily_complete' | 'daily_incomplete' | 'daily_scattered' | 'no_data'
    }
    """
    from models import PowerCompanyBill, PowerCompanyDaily

    total_days = (end_date - start_date).days + 1

    # 1. 查询逐日明细
    daily_records = PowerCompanyDaily.query.filter(
        PowerCompanyDaily.record_date >= start_date,
        PowerCompanyDaily.record_date <= end_date
    ).all()

    daily_map = {d.record_date: d.total_kwh for d in daily_records}
    daily_sum = round(sum(daily_map.values()), 2)
    daily_valid_days = len(daily_map)
    daily_is_complete = (daily_valid_days == total_days)

    missing_days = []
    current = start_date
    while current <= end_date:
        if current not in daily_map:
            missing_days.append(current)
        current += timedelta(days=1)

    # 2. 查询区间总账单
    # 条件：bill 的区间必须完全覆盖查询区间
    # 即 bill.start <= query.start AND bill.end >= query.end
    bill = PowerCompanyBill.query.filter(
        PowerCompanyBill.period_start <= start_date,
        PowerCompanyBill.period_end >= end_date
    ).first()

    # 判断 daily 是否连续（最大连续区间 >= 2天）
    def find_longest_consecutive(dates_set):
        if not dates_set:
            return 0
        valid_dates = sorted(dates_set)
        best = 1
        curr = 1
        for i in range(1, len(valid_dates)):
            if (valid_dates[i] - valid_dates[i-1]).days == 1:
                curr += 1
                best = max(best, curr)
            else:
                curr = 1
        return best

    longest_consecutive = find_longest_consecutive(set(daily_map.keys()))
    daily_is_scattered = (longest_consecutive < 2 and daily_valid_days > 0)

    # 3. 按优先级返回
    if bill:
        # 有 bill，优先用 bill
        if daily_is_complete:
            status = 'bill_complete'
            label = f'区间账单（{bill.period_start}~{bill.period_end}）+ 逐日完整'
        elif daily_valid_days > 0:
            status = 'bill_incomplete'
            label = f'区间账单（{bill.period_start}~{bill.period_end}）'
        else:
            status = 'bill_only'
            label = f'区间账单（{bill.period_start}~{bill.period_end}）'

        return {
            'power_kwh': bill.total_kwh,
            'source': 'bill',
            'source_label': label,
            'bill': bill,
            'daily_map': daily_map,
            'daily_valid_days': daily_valid_days,
            'daily_total_days': total_days,
            'daily_missing_days': missing_days,
            'daily_is_complete': daily_is_complete,
            'status': status
        }

    elif daily_valid_days > 0:
        # 无 bill，但有 daily → 用 daily 求和
        if daily_is_complete:
            status = 'daily_complete'
            label = f'逐日合计（{daily_valid_days}/{total_days}天完整）'
        elif daily_is_scattered:
            status = 'daily_scattered'
            label = f'逐日零散合计（{daily_valid_days}天，不连续）'
        else:
            status = 'daily_incomplete'
            label = f'逐日部分合计（{daily_valid_days}/{total_days}天）'

        return {
            'power_kwh': daily_sum,
            'source': 'daily',
            'source_label': label,
            'bill': None,
            'daily_map': daily_map,
            'daily_valid_days': daily_valid_days,
            'daily_total_days': total_days,
            'daily_missing_days': missing_days,
            'daily_is_complete': daily_is_complete,
            'status': status
        }

    else:
        # 什么都没有
        return {
            'power_kwh': None,
            'source': None,
            'source_label': None,
            'bill': None,
            'daily_map': {},
            'daily_valid_days': 0,
            'daily_total_days': total_days,
            'daily_missing_days': missing_days,
            'daily_is_complete': False,
            'status': 'no_data'
        }
