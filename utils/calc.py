from datetime import datetime, timedelta
from models import db, MeterReading, DailyStat, MeterPoint, MeterChange, Room, PowerCompanyDaily

from sqlalchemy import func, and_

POINT_SEQUENCE = [(1,2,'00:00~10:00'), (2,3,'10:00~12:00'), 
                  (3,4,'12:00~15:00'), (4,5,'15:00~18:00'),
                  (5,6,'18:00~21:00'), (6,7,'21:00~24:00')]


def get_readings_for_date(room_id, reading_date, resource_type='electric'):
    """获取某房间某天指定资源类型的读数，默认只取电表"""
    rows = MeterReading.query.filter(
        MeterReading.room_id == room_id,
        MeterReading.reading_date == reading_date,
        MeterReading.resource_type == resource_type
    ).all()
    return {r.point_id: r.reading_value for r in rows}


def get_last_valid_before(room_id, reading_date, resource_type='electric'):
    """获取某天之前最近的有效读数"""
    for i in range(1, 30):
        d = reading_date - timedelta(days=i)
        readings = get_readings_for_date(room_id, d, resource_type)
        if readings:
            max_pt = max(readings.keys())
            return d, max_pt, readings[max_pt]
    return None, None, None


def get_first_valid_after(room_id, reading_date, resource_type='electric'):
    """获取某天之后最近的有效读数"""
    for i in range(1, 30):
        d = reading_date + timedelta(days=i)
        readings = get_readings_for_date(room_id, d, resource_type)
        if readings:
            min_pt = min(readings.keys())
            return d, min_pt, readings[min_pt]
    return None, None, None

def get_cross_period_usage(room_id, start_date, end_date, resource_type='electric', strict=True):
    """
    严格基于 MeterReading 实际读数的跨期用电计算。
    :param strict: True=区间内无有效读数则返回 (None,None,None,0)；
                   False=允许向前向后扩展查找（兼容旧逻辑，但建议不使用）
    """
    # 优先使用智能抄表数据（已确认）
    # first = SmartReading.query.filter(
    #     SmartReading.room_id == room_id,
    #     SmartReading.read_date >= start_date,
    #     SmartReading.read_date <= end_date,
    #     SmartReading.confirmed == True
    # ).order_by(SmartReading.read_date.asc(), SmartReading.read_time.asc()).first()

    # last = SmartReading.query.filter(
    #     SmartReading.room_id == room_id,
    #     SmartReading.read_date >= start_date,
    #     SmartReading.read_date <= end_date,
    #     SmartReading.confirmed == True
    # ).order_by(SmartReading.read_date.desc(), SmartReading.read_time.desc()).first()

    # if first and last:
    #     cross_kwh = last.reading - first.reading
    #     first_info = {'date': first.read_date, 'point': '智能抄表', 'value': first.reading}
    #     last_info = {'date': last.read_date, 'point': '智能抄表', 'value': last.reading}
    #     days_span = (last.read_date - first.read_date).days + 1
    #     return round(cross_kwh, 2), first_info, last_info, days_span

    # 1. 区间内最早有效读数
    first = MeterReading.query.filter(
        MeterReading.room_id == room_id,
        MeterReading.reading_date >= start_date,
        MeterReading.reading_date <= end_date,
        MeterReading.resource_type == resource_type,   # 动态传入
        MeterReading.reading_value.isnot(None)
    ).order_by(
        MeterReading.reading_date.asc(),
        MeterReading.point_id.asc()
    ).first()

    # 2. 区间内最晚有效读数
    last = MeterReading.query.filter(
        MeterReading.room_id == room_id,
        MeterReading.reading_date >= start_date,
        MeterReading.reading_date <= end_date,
        MeterReading.resource_type == resource_type,   # 动态传入
        MeterReading.reading_value.isnot(None)
    ).order_by(
        MeterReading.reading_date.desc(),
        MeterReading.point_id.desc()
    ).first()

    if first is None or last is None:
        if strict:
            return None, None, None, 0
        else:
            # 扩展查找（旧逻辑，保留但建议不要使用）
            return _get_cross_period_usage_extended(room_id, start_date, end_date)

    # 如果首尾日期相同且同一个点，尝试取当日极值
    if first.reading_date == last.reading_date and first.point_id == last.point_id:
        day_readings = MeterReading.query.filter(
            MeterReading.room_id == room_id,
            MeterReading.reading_date == first.reading_date,
            MeterReading.resource_type == resource_type   # ← 添加这一行
        ).all()
        if len(day_readings) >= 2:
            min_r = min(day_readings, key=lambda x: x.reading_value)
            max_r = max(day_readings, key=lambda x: x.reading_value)
            cross_kwh = max_r.reading_value - min_r.reading_value
            first_info = {
                'date': min_r.reading_date,
                'point': MeterPoint.query.get(min_r.point_id).point_name,
                'value': min_r.reading_value
            }
            last_info = {
                'date': max_r.reading_date,
                'point': MeterPoint.query.get(max_r.point_id).point_name,
                'value': max_r.reading_value
            }
            return round(cross_kwh, 2), first_info, last_info, 1
        else:
            return None, None, None, 0

    cross_kwh = last.reading_value - first.reading_value
    days_span = (last.reading_date - first.reading_date).days + 1

    # first_info = {
    #     'date': first.reading_date,
    #     'point': MeterPoint.query.get(first.point_id).point_name if first.point_id else '',
    #     'value': first.reading_value
    # }
    # last_info = {
    #     'date': last.reading_date,
    #     'point': MeterPoint.query.get(last.point_id).point_name if last.point_id else '',
    #     'value': last.reading_value
    # }
    first_point = MeterPoint.query.get(first.point_id)
    last_point = MeterPoint.query.get(last.point_id)
    first_info = {
        'date': first.reading_date,
        'point': first_point.point_name if first_point else str(first.point_id),
        'value': first.reading_value
    }
    last_info = {
        'date': last.reading_date,
        'point': last_point.point_name if last_point else str(last.point_id),
        'value': last.reading_value
    }
    
    return round(cross_kwh, 2), first_info, last_info, days_span


def _get_cross_period_usage_extended(room_id, start_date, end_date):
    """
    原始的扩展查找逻辑（非严格模式），保留用于兼容。
    建议不要使用，直接返回 None。
    """
    # 如果你有旧的扩展逻辑可以放这里，否则直接返回 None
    return None, None, None, 0

def get_cross_period_usage_bulk(room_ids, start_date, end_date, resource_type='electric'):
    """
    批量获取多个房间的跨期用电（严格模式）
    使用两次独立查询分别获取首尾读数，确保数据准确
    """
    if not room_ids:
        return {}

    # 定义有效点位（电表为 1~7）
    valid_points = [1, 2, 3, 4, 5, 6, 7]
    print(f"🔍 调用 get_cross_period_usage_bulk with resource_type={resource_type}")

    # ===== 1. 获取每个房间的最早读数 =====
    first_subq = db.session.query(
        MeterReading.room_id,
        func.min(MeterReading.reading_date).label('min_date')
    ).filter(
        MeterReading.room_id.in_(room_ids),
        MeterReading.reading_date >= start_date,
        MeterReading.reading_date <= end_date,
        MeterReading.resource_type == resource_type,
        MeterReading.point_id.in_(valid_points),   # ← 强制过滤
        MeterReading.reading_value.isnot(None)
    ).group_by(MeterReading.room_id).subquery()

    first_readings = db.session.query(
        MeterReading.room_id,
        MeterReading.reading_date,
        MeterReading.point_id,
        MeterReading.reading_value
    ).join(
        first_subq,
        and_(
            MeterReading.room_id == first_subq.c.room_id,
            MeterReading.reading_date == first_subq.c.min_date
        )
    ).filter(
        MeterReading.resource_type == resource_type,   # ← 新增
        MeterReading.point_id.in_(valid_points)        # ← 新增
    ).order_by(
        MeterReading.room_id,
        MeterReading.point_id.asc()
    ).all()

    first_readings = [r for r in first_readings if r.point_id in valid_points]

    first_map = {}
    for r in first_readings:
        if r.room_id not in first_map:
            first_map[r.room_id] = r

    # ===== 2. 获取每个房间的最晚读数 =====
    last_subq = db.session.query(
        MeterReading.room_id,
        func.max(MeterReading.reading_date).label('max_date')
    ).filter(
        MeterReading.room_id.in_(room_ids),
        MeterReading.reading_date >= start_date,
        MeterReading.reading_date <= end_date,
        MeterReading.resource_type == resource_type,
        MeterReading.point_id.in_(valid_points),   # ← 强制过滤
        MeterReading.reading_value.isnot(None)
    ).group_by(MeterReading.room_id).subquery()

    last_readings = db.session.query(
        MeterReading.room_id,
        MeterReading.reading_date,
        MeterReading.point_id,
        MeterReading.reading_value
    ).join(
        last_subq,
        and_(
            MeterReading.room_id == last_subq.c.room_id,
            MeterReading.reading_date == last_subq.c.max_date
        )
    ).filter(
        MeterReading.resource_type == resource_type,   # ← 新增
        MeterReading.point_id.in_(valid_points)        # ← 新增
    ).order_by(
        MeterReading.room_id,
        MeterReading.point_id.desc()
    ).all()

    last_map = {}
    for r in last_readings:
        if r.room_id not in last_map:
            last_map[r.room_id] = r

    # ===== 3. 获取所有点位名称 =====
    all_points = MeterPoint.query.all()
    point_names = {p.id: p.point_name for p in all_points}

    # ===== 4. 组装结果 =====
    results = {}
    for rid in room_ids:
        first = first_map.get(rid)
        last = last_map.get(rid)

        if first is None or last is None:
            results[rid] = (None, None, None, 0)
            continue

        # 如果首尾日期相同且同一点，尝试取当日极值
        if first.reading_date == last.reading_date and first.point_id == last.point_id:
            day_readings = MeterReading.query.filter(
                MeterReading.room_id == rid,
                MeterReading.reading_date == first.reading_date,
                MeterReading.resource_type == resource_type,
                MeterReading.point_id.in_(valid_points)   # ← 强制过滤
            ).all()
            if len(day_readings) >= 2:
                min_r = min(day_readings, key=lambda x: x.reading_value)
                max_r = max(day_readings, key=lambda x: x.reading_value)
                cross_kwh = max_r.reading_value - min_r.reading_value
                first_info = {
                    'date': min_r.reading_date,
                    'point': point_names.get(min_r.point_id, ''),
                    'value': min_r.reading_value
                }
                last_info = {
                    'date': max_r.reading_date,
                    'point': point_names.get(max_r.point_id, ''),
                    'value': max_r.reading_value
                }
                results[rid] = (round(cross_kwh, 2), first_info, last_info, 1)
                continue
            else:
                results[rid] = (None, None, None, 0)
                continue

        cross_kwh = last.reading_value - first.reading_value
        days_span = (last.reading_date - first.reading_date).days + 1

        first_info = {
            'date': first.reading_date,
            'point': point_names.get(first.point_id, ''),
            'value': first.reading_value
        }
        last_info = {
            'date': last.reading_date,
            'point': point_names.get(last.point_id, ''),
            'value': last.reading_value
        }
        results[rid] = (round(cross_kwh, 2), first_info, last_info, days_span)

    return results


# ==================== 修改 utils/calc.py ====================
def calculate_day_total(room_id, reading_date, resource_type='electric'):
    """
    计算单日总电量 —— 严格基于当天读数
    不跨天、不估算，数据不足时返回0
    """
    readings = get_readings_for_date(room_id, reading_date, resource_type)

    # 无读数
    if not readings:
        return 0, 0, 0, "全日漏抄，无数据", 'missing'

    # 只有1个读数 -> 数据不足
    if len(readings) == 1:
        single_point_id = list(readings.keys())[0]
        single_value = readings[single_point_id]
        note = f"单点读数({single_point_id})={single_value}，数据不足，日总为0"
        return 0, 0, 0, note, 'incomplete'

    # 2个及以上读数，正常计算
    points_sorted = sorted(readings.keys())
    total = 0.0
    exact = 0.0
    notes = []

    for i in range(len(points_sorted) - 1):
        start = points_sorted[i]
        end = points_sorted[i+1]
        val = round(readings[end] - readings[start], 2)
        if val < 0:
            notes.append(f"{start}~{end} 读数异常({val})，可能抄错或换表")
        total += val
        exact += val

    status = 'complete' if len(readings) == 7 else 'partial'
    note_str = '；'.join(notes) if notes else ('完整7点' if len(readings) == 7 else f'{len(readings)}个读数点')

    return round(total, 2), round(exact, 2), 0, note_str, status


# ==================== 修改 recalculate_from_date ====================
def recalculate_from_date(room_id, from_date, resource_type='electric'):
    """从某日期开始逐日重算，只累加有效日总（complete/partial）"""
    room = Room.query.get(room_id)
    end_date = datetime.now().date()

    current = from_date
    cumulative = get_cumulative_start(room_id, from_date)

    while current <= end_date:
        total, exact, estimated, note, status = calculate_day_total(room_id, current, resource_type)

        # 只有完整或部分有效数据才累加
        if status in ('complete', 'partial'):
            cumulative = round(cumulative + total, 2)

        stat = DailyStat.query.filter_by(room_id=room_id, stat_date=current).first()
        if not stat:
            stat = DailyStat(room_id=room_id, stat_date=current)
            db.session.add(stat)

        stat.total_kwh = total
        stat.exact_kwh = exact
        stat.estimated_kwh = 0
        stat.total_cost = round(total * room.price_per_kwh, 2)
        stat.cumulative_kwh = cumulative
        stat.status = status
        stat.estimation_note = note

        current += timedelta(days=1)

    db.session.commit()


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


def get_cumulative_start(room_id, reading_date, resource_type='electric'):
    """获取累计起点——从最近的有效数据开始"""
    room = Room.query.get(room_id)

    # 1. 检查换表记录
    change = MeterChange.query.filter(
        MeterChange.room_id == room_id,
        MeterChange.change_date <= reading_date
    ).order_by(MeterChange.change_date.desc()).first()

    if change:
        change_day_readings = get_readings_for_date(room_id, change.change_date, resource_type)
        if change_day_readings:
            max_pt = max(change_day_readings.keys())
            return change_day_readings[max_pt]
        return change.new_initial_reading

    # 2. 找最近的有效 DailyStat
    prev_stats = DailyStat.query.filter(
        DailyStat.room_id == room_id,
        DailyStat.stat_date < reading_date,
        DailyStat.status.in_(['complete', 'partial'])  # 只认有效数据
    ).order_by(DailyStat.stat_date.desc()).first()

    if prev_stats:
        return prev_stats.cumulative_kwh

    # 3. 使用房间初始底数
    return room.initial_reading


# # ==================== 优化：增量重算，不重算已有数据 ====================
# def recalculate_from_date(room_id, from_date):
#     """从某日期开始逐日重算 - 强制重新计算所有日期"""
#     room = Room.query.get(room_id)
#     end_date = datetime.now().date()

#     # 强制从 from_date 开始重新计算
#     current = from_date
#     cumulative = get_cumulative_start(room_id, from_date)

#     while current <= end_date:
#         total, exact, estimated, note, status = calculate_day_total(room_id, current)

#         cumulative = round(cumulative + total, 2)

#         stat = DailyStat.query.filter_by(room_id=room_id, stat_date=current).first()
#         if not stat:
#             stat = DailyStat(room_id=room_id, stat_date=current)
#             db.session.add(stat)

#         stat.total_kwh = total
#         stat.exact_kwh = exact
#         stat.estimated_kwh = estimated
#         stat.total_cost = round(total * room.price_per_kwh, 2)
#         stat.cumulative_kwh = cumulative
#         stat.status = status
#         stat.estimation_note = note

#         current += timedelta(days=1)

#     db.session.commit()


# ==================== 批量聚合查询：用于周期总用电（日总累计）====================
def get_period_stats_bulk(room_ids, start_date, end_date, resource_type='electric'):
    """批量获取多个房间的周期统计——只统计有效数据"""
    results = db.session.query(
        DailyStat.room_id,
        func.coalesce(func.sum(DailyStat.total_kwh), 0).label('total_kwh'),
        func.coalesce(func.sum(DailyStat.exact_kwh), 0).label('exact_kwh'),
        func.coalesce(func.sum(DailyStat.total_cost), 0).label('total_cost'),
        func.count(func.distinct(DailyStat.stat_date)).label('valid_days')
    ).filter(
        DailyStat.room_id.in_(room_ids),
        DailyStat.stat_date >= start_date,
        DailyStat.stat_date <= end_date,
        DailyStat.resource_type == resource_type,
        DailyStat.status.in_(['complete', 'partial'])  # 只统计有效数据
    ).group_by(DailyStat.room_id).all()

    all_days = (end_date - start_date).days + 1

    stats_map = {}
    for r in results:
        stats_map[r.room_id] = {
            'total_kwh': round(float(r.total_kwh), 2),
            'exact_kwh': round(float(r.exact_kwh), 2),
            'estimated_kwh': 0,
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
    """单房间周期统计——只统计有效数据，不包含估算"""
    stats = DailyStat.query.filter(
        DailyStat.room_id == room_id,
        DailyStat.stat_date >= start_date,
        DailyStat.stat_date <= end_date
    ).all()

    # 只统计有效数据（complete/partial）
    valid_stats = [s for s in stats if s.status in ('complete', 'partial')]
    
    total_kwh = sum(s.total_kwh for s in valid_stats)
    exact_kwh = sum(s.exact_kwh for s in valid_stats)
    total_cost = sum(s.total_cost for s in valid_stats)
    valid_days = len(valid_stats)
    all_days = (end_date - start_date).days + 1

    # 跨期用电单独计算（严格模式，基于 MeterReading）
    cross_result = get_cross_period_usage(room_id, start_date, end_date, strict=True)
    if cross_result[0] is None:
        cross_kwh = None
        first_info = None
        last_info = None
        days_span = 0
    else:
        cross_kwh, first_info, last_info, days_span = cross_result

    return {
        'total_kwh': round(total_kwh, 2),
        'exact_kwh': round(exact_kwh, 2),
        'estimated_kwh': 0,  # 禁用估算
        'total_cost': round(total_cost, 2),
        'valid_days': valid_days,
        'all_days': all_days,
        'cross_kwh': cross_kwh,
        'first_info': first_info,
        'last_info': last_info,
        'days_span': days_span
    }


# ==================== 整栋统计：跨期用电和日总累计分开计算 ====================
def get_building_stats(start_date, end_date, resource_type='electric'):
    """
    一次性获取整栋所有统计数据
    """
    rooms = Room.query.filter_by(status='active').all()
    room_ids = [r.id for r in rooms]
    room_map = {r.id: r for r in rooms}

    # 1. 批量获取日总累计（DailyStat 累加）
    period_stats = get_period_stats_bulk(room_ids, start_date, end_date, resource_type)

    # 2. 批量获取跨期实际用电（严格模式）
    cross_results = get_cross_period_usage_bulk(room_ids, start_date, end_date, resource_type)

    # 3. 合并结果
    total_cross = 0
    total_system = 0
    total_exact = 0
    total_estimated = 0
    room_cross_list = []
    has_cross_data = False  # 标记是否有有效的跨期数据

    for rid in room_ids:
        room = room_map[rid]
        cross_kwh, first_info, last_info, days_span = cross_results[rid]

        # ===== 关键修改：处理 None =====
        if cross_kwh is None:
            # 无有效数据，cross_kwh 保持 None
            period_stats[rid]['cross_kwh'] = None
            period_stats[rid]['first_info'] = None
            period_stats[rid]['last_info'] = None
            period_stats[rid]['days_span'] = 0
        else:
            total_cross += cross_kwh
            has_cross_data = True
            period_stats[rid]['cross_kwh'] = cross_kwh
            period_stats[rid]['first_info'] = first_info
            period_stats[rid]['last_info'] = last_info
            period_stats[rid]['days_span'] = days_span

        total_system += period_stats[rid]['total_kwh']
        total_exact += period_stats[rid]['exact_kwh']
        total_estimated += period_stats[rid]['estimated_kwh']

        # 组装 room_cross_list（用于展示明细）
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
        'total_cross': round(total_cross, 2) if has_cross_data else None,  # ← 如果没有有效数据，返回 None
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

# ==================== 首页对账：查询区间内数据完整性判断 ====================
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

    # 2. 查询区间总账单 — 优先匹配"恰好等于"查询区间的 bill
    # 先找恰好等于的
    exact_bill = PowerCompanyBill.query.filter(
        PowerCompanyBill.period_start == start_date,
        PowerCompanyBill.period_end == end_date
    ).first()

    # 再找覆盖查询区间的（作为备选）
    cover_bills = PowerCompanyBill.query.filter(
        PowerCompanyBill.period_start <= start_date,
        PowerCompanyBill.period_end >= end_date
    ).all()

    # 选择最精确的 bill：优先恰好等于，其次选择覆盖区间最短的那个
    if exact_bill:
        bill = exact_bill
        bill_match_type = 'exact'
    elif cover_bills:
        # 选择覆盖区间最短（最精确）的 bill
        bill = min(cover_bills, key=lambda b: (b.period_end - b.period_start).days)
        bill_match_type = 'cover'
    else:
        bill = None
        bill_match_type = None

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
            if bill_match_type == 'exact':
                status = 'bill_complete'
                label = f'区间账单（{bill.period_start}~{bill.period_end}）+ 逐日完整'
            else:
                status = 'bill_cover_complete'
                label = f'区间账单覆盖（{bill.period_start}~{bill.period_end}）+ 逐日完整'
        elif daily_valid_days > 0:
            if bill_match_type == 'exact':
                status = 'bill_incomplete'
                label = f'区间账单（{bill.period_start}~{bill.period_end}）'
            else:
                status = 'bill_cover_incomplete'
                label = f'区间账单覆盖（{bill.period_start}~{bill.period_end}）'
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
            'status': status,
            'bill_match_type': bill_match_type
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
            'status': status,
            'bill_match_type': None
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
            'status': 'no_data',
            'bill_match_type': None
        }

def get_floor_period_stats(start_date, end_date):
    """按楼层统计时间段内的总用电（日累计总和）"""
    results = db.session.query(
        Room.floor,
        func.coalesce(func.sum(DailyStat.total_kwh), 0).label('total')
    ).outerjoin(DailyStat, Room.id == DailyStat.room_id) \
     .filter(Room.status == 'active',
             DailyStat.stat_date >= start_date,
             DailyStat.stat_date <= end_date) \
     .group_by(Room.floor).all()
    return {r.floor: round(float(r.total), 2) for r in results}
