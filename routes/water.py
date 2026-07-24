# routes/water.py
from flask import Blueprint, request, jsonify, render_template, redirect, url_for, flash
from models import db, Room, Meter, MeterReading, DailyStat, SystemConfig, ExternalBill
from datetime import datetime, timedelta
from sqlalchemy import func, and_
import calendar

bp = Blueprint('water', __name__, url_prefix='/water')

# ========== 辅助：获取水费价格 ==========
def get_cold_water_price():
    config = SystemConfig.query.filter_by(config_key='cold_water_price').first()
    return float(config.config_value) if config else 4.0

def get_hot_water_price():
    config = SystemConfig.query.filter_by(config_key='hot_water_price').first()
    return float(config.config_value) if config else 5.0

# ========== 辅助：获取周期日期 ==========
def get_period_dates(period, request_obj=None):
    """统一处理周期参数，支持自定义日期"""
    today = datetime.now().date()
    
    if period == 'today':
        return today, today
    elif period == 'week':
        return today - timedelta(days=today.weekday()), today
    elif period == 'month':
        return today.replace(day=1), today
    elif period == 'last_month':
        last_month = today.replace(day=1) - timedelta(days=1)
        return last_month.replace(day=1), last_month
    else:
        # custom 模式：从 request 中读取 start 和 end
        if request_obj:
            start_str = request_obj.args.get('start', today.replace(day=1).strftime('%Y-%m-%d'))
            end_str = request_obj.args.get('end', today.strftime('%Y-%m-%d'))
        else:
            start_str = today.replace(day=1).strftime('%Y-%m-%d')
            end_str = today.strftime('%Y-%m-%d')
        
        start = datetime.strptime(start_str, '%Y-%m-%d').date()
        end = datetime.strptime(end_str, '%Y-%m-%d').date()
        return start, end

# ========== 辅助：获取房间用水量（跨期） ==========
def get_room_water_usage(room_id, start_date, end_date):
    """获取某个房间在时间段内的冷水和热水用量"""
    result = {'cold': 0, 'hot': 0, 'cold_cost': 0, 'hot_cost': 0, 'total': 0, 'total_cost': 0}
    
    cold_price = get_cold_water_price()
    hot_price = get_hot_water_price()
    
    # 冷水
    cold_readings = MeterReading.query.filter(
        MeterReading.room_id == room_id,
        MeterReading.resource_type == 'cold_water',
        MeterReading.reading_date >= start_date,
        MeterReading.reading_date <= end_date,
        MeterReading.reading_value.isnot(None)
    ).order_by(MeterReading.reading_date.asc(), MeterReading.point_id.asc()).all()
    
    if len(cold_readings) >= 2:
        cold_usage = cold_readings[-1].reading_value - cold_readings[0].reading_value
        if cold_usage < 0:
            cold_usage = 0
        result['cold'] = round(cold_usage, 2)
        result['cold_cost'] = round(cold_usage * cold_price, 2)
    
    # 热水
    hot_readings = MeterReading.query.filter(
        MeterReading.room_id == room_id,
        MeterReading.resource_type == 'hot_water',
        MeterReading.reading_date >= start_date,
        MeterReading.reading_date <= end_date,
        MeterReading.reading_value.isnot(None)
    ).order_by(MeterReading.reading_date.asc(), MeterReading.point_id.asc()).all()
    
    if len(hot_readings) >= 2:
        hot_usage = hot_readings[-1].reading_value - hot_readings[0].reading_value
        if hot_usage < 0:
            hot_usage = 0
        result['hot'] = round(hot_usage, 2)
        result['hot_cost'] = round(hot_usage * hot_price, 2)
    
    result['total'] = round(result['cold'] + result['hot'], 2)
    result['total_cost'] = round(result['cold_cost'] + result['hot_cost'], 2)
    
    return result

# ========== 辅助：获取整栋楼用水汇总 ==========
def get_building_water_stats(start_date, end_date):
    """获取整栋楼用水统计"""
    rooms = Room.query.filter_by(status='active').all()
    total_cold = 0
    total_hot = 0
    total_cold_cost = 0
    total_hot_cost = 0
    room_stats = []
    
    for room in rooms:
        stats = get_room_water_usage(room.id, start_date, end_date)
        room_stats.append({
            'room': room,
            'stats': stats
        })
        total_cold += stats['cold']
        total_hot += stats['hot']
        total_cold_cost += stats['cold_cost']
        total_hot_cost += stats['hot_cost']
    
    return {
        'total_cold': round(total_cold, 2),
        'total_hot': round(total_hot, 2),
        'total_usage': round(total_cold + total_hot, 2),
        'total_cost': round(total_cold_cost + total_hot_cost, 2),
        'room_stats': room_stats
    }

# ========== 辅助：获取月度用水趋势 ==========
def get_monthly_water_trend(months=6):
    """获取近N个月的月度用水趋势"""
    today = datetime.now().date()
    result = []
    
    for i in range(months - 1, -1, -1):
        # 计算月份的开始和结束
        year = today.year
        month = today.month - i
        while month <= 0:
            month += 12
            year -= 1
        
        start_date = datetime(year, month, 1).date()
        if month == 12:
            end_date = datetime(year + 1, 1, 1).date() - timedelta(days=1)
        else:
            end_date = datetime(year, month + 1, 1).date() - timedelta(days=1)
        
        # 查询该月所有水表读数（冷水+热水）
        cold_total = 0
        hot_total = 0
        
        # 冷水
        cold_readings = MeterReading.query.filter(
            MeterReading.resource_type == 'cold_water',
            MeterReading.reading_date >= start_date,
            MeterReading.reading_date <= end_date,
            MeterReading.reading_value.isnot(None)
        ).order_by(MeterReading.reading_date.asc()).all()
        if len(cold_readings) >= 2:
            cold_total = cold_readings[-1].reading_value - cold_readings[0].reading_value
            cold_total = max(0, cold_total)
        
        # 热水
        hot_readings = MeterReading.query.filter(
            MeterReading.resource_type == 'hot_water',
            MeterReading.reading_date >= start_date,
            MeterReading.reading_date <= end_date,
            MeterReading.reading_value.isnot(None)
        ).order_by(MeterReading.reading_date.asc()).all()
        if len(hot_readings) >= 2:
            hot_total = hot_readings[-1].reading_value - hot_readings[0].reading_value
            hot_total = max(0, hot_total)
        
        result.append({
            'month': f'{year}-{month:02d}',
            'cold': round(cold_total, 2),
            'hot': round(hot_total, 2),
            'total': round(cold_total + hot_total, 2)
        })
    
    return result

# ========== 概览页面 ==========
@bp.route('/')
def index():
    """水费管理概览页面"""
    today = datetime.now().date()
    period = request.args.get('period', 'month')
    start, end = get_period_dates(period, request)
    
    # 获取水费价格
    cold_price = get_cold_water_price()
    hot_price = get_hot_water_price()
    
    # 获取用水统计
    stats = get_building_water_stats(start, end)
    
    # 获取月度趋势
    monthly_trend = get_monthly_water_trend(6)
    
    # 获取所有房间
    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
    
    # 房间用水明细（用于卡片/列表视图）
    room_water_list = []
    for room in rooms:
        usage = get_room_water_usage(room.id, start, end)
        room_water_list.append({
            'room': room,
            'usage': usage
        })
    
    # 按楼层分组
    floors = {}
    for item in room_water_list:
        floor = item['room'].floor
        if floor not in floors:
            floors[floor] = []
        floors[floor].append(item)
    sorted_floors = sorted(floors.items(), key=lambda x: x[0])
    
    # 用水分布数据（堆叠柱状图用）
    water_distribution = []
    for item in room_water_list:
        water_distribution.append({
            'name': item['room'].name,
            'floor': item['room'].floor,
            'floor_label': '公共' if item['room'].floor == 0 else f'{item["room"].floor}层',
            'cold': item['usage']['cold'],
            'hot': item['usage']['hot'],
            'total': item['usage']['total']
        })
    
    return render_template('water/index.html',
                         now=datetime.now(),
                         start=start,
                         end=end,
                         period=period,
                         cold_price=cold_price,
                         hot_price=hot_price,
                         stats=stats,
                         monthly_trend=monthly_trend,
                         room_water_list=room_water_list,
                         sorted_floors=sorted_floors,
                         water_distribution=water_distribution)


# ========== 房间用水详情 ==========
@bp.route('/room/<int:room_id>')
def room_detail(room_id):
    """房间用水详情页面"""
    room = Room.query.get_or_404(room_id)
    today = datetime.now().date()
    period = request.args.get('period', 'month')
    view = request.args.get('view', 'daily')
    
    # 获取日期区间
    start, end = get_period_dates(period, request)
    
    # 获取所有房间（用于下拉切换）
    all_rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
    
    # 获取水费价格
    cold_price = get_cold_water_price()
    hot_price = get_hot_water_price()
    
    # ===== 1. 跨期用水计算 =====
    cold_readings = MeterReading.query.filter(
        MeterReading.room_id == room_id,
        MeterReading.resource_type == 'cold_water',
        MeterReading.reading_date >= start,
        MeterReading.reading_date <= end,
        MeterReading.reading_value.isnot(None)
    ).order_by(MeterReading.reading_date.asc(), MeterReading.point_id.asc()).all()
    
    hot_readings = MeterReading.query.filter(
        MeterReading.room_id == room_id,
        MeterReading.resource_type == 'hot_water',
        MeterReading.reading_date >= start,
        MeterReading.reading_date <= end,
        MeterReading.reading_value.isnot(None)
    ).order_by(MeterReading.reading_date.asc(), MeterReading.point_id.asc()).all()
    
    cold_cross = 0
    hot_cross = 0
    cross_usage = None
    cross_cost = 0
    first_info = None
    last_info = None
    
    if len(cold_readings) >= 2:
        cold_cross = cold_readings[-1].reading_value - cold_readings[0].reading_value
        cold_cross = max(0, cold_cross)
        first_info = {'date': cold_readings[0].reading_date.strftime('%Y-%m-%d')}
        last_info = {'date': cold_readings[-1].reading_date.strftime('%Y-%m-%d')}
    
    if len(hot_readings) >= 2:
        hot_cross = hot_readings[-1].reading_value - hot_readings[0].reading_value
        hot_cross = max(0, hot_cross)
        if not first_info:
            first_info = {'date': hot_readings[0].reading_date.strftime('%Y-%m-%d')}
        if not last_info:
            last_info = {'date': hot_readings[-1].reading_date.strftime('%Y-%m-%d')}
    
    cross_usage = round(cold_cross + hot_cross, 2)
    cross_cost = round(cold_cross * cold_price + hot_cross * hot_price, 2)
    
    # ===== 2. 每日明细数据 =====
    daily_data = []
    current = start
    while current <= end:
        cold_day = MeterReading.query.filter(
            MeterReading.room_id == room_id,
            MeterReading.reading_date == current,
            MeterReading.resource_type == 'cold_water'
        ).first()
        hot_day = MeterReading.query.filter(
            MeterReading.room_id == room_id,
            MeterReading.reading_date == current,
            MeterReading.resource_type == 'hot_water'
        ).first()
        
        cold_val = cold_day.reading_value if cold_day else None
        hot_val = hot_day.reading_value if hot_day else None
        
        day_cold = 0
        day_hot = 0
        day_total = None
        day_cost = None
        status = 'missing'
        
        if cold_val is not None and hot_val is not None:
            status = 'complete'
        elif cold_val is not None or hot_val is not None:
            status = 'partial'
        
        # 计算日增量（与前一次读数比较）
        prev_cold = MeterReading.query.filter(
            MeterReading.room_id == room_id,
            MeterReading.reading_date < current,
            MeterReading.resource_type == 'cold_water'
        ).order_by(MeterReading.reading_date.desc()).first()
        prev_hot = MeterReading.query.filter(
            MeterReading.room_id == room_id,
            MeterReading.reading_date < current,
            MeterReading.resource_type == 'hot_water'
        ).order_by(MeterReading.reading_date.desc()).first()
        
        if cold_val is not None and prev_cold:
            day_cold = cold_val - prev_cold.reading_value
            day_cold = max(0, day_cold)
        if hot_val is not None and prev_hot:
            day_hot = hot_val - prev_hot.reading_value
            day_hot = max(0, day_hot)
        
        if day_cold > 0 or day_hot > 0:
            day_total = round(day_cold + day_hot, 2)
            day_cost = round(day_cold * cold_price + day_hot * hot_price, 2)
        
        daily_data.append({
            'date': current.strftime('%Y-%m-%d'),
            'cold_reading': cold_val,
            'hot_reading': hot_val,
            'cold': round(day_cold, 2),
            'hot': round(day_hot, 2),
            'total': day_total,
            'cost': day_cost,
            'status': status
        })
        current += timedelta(days=1)
    
    # ===== 3. 月度趋势数据 =====
    monthly_data = []
    for i in range(11, -1, -1):
        m_date = today.replace(day=1) - timedelta(days=30*i)
        m_start = m_date.replace(day=1)
        if m_date.month == 12:
            m_end = datetime(m_date.year + 1, 1, 1).date() - timedelta(days=1)
        else:
            m_end = datetime(m_date.year, m_date.month + 1, 1).date() - timedelta(days=1)
        
        m_cold = MeterReading.query.filter(
            MeterReading.room_id == room_id,
            MeterReading.resource_type == 'cold_water',
            MeterReading.reading_date >= m_start,
            MeterReading.reading_date <= m_end,
            MeterReading.reading_value.isnot(None)
        ).order_by(MeterReading.reading_date.asc()).all()
        m_hot = MeterReading.query.filter(
            MeterReading.room_id == room_id,
            MeterReading.resource_type == 'hot_water',
            MeterReading.reading_date >= m_start,
            MeterReading.reading_date <= m_end,
            MeterReading.reading_value.isnot(None)
        ).order_by(MeterReading.reading_date.asc()).all()
        
        m_cold_total = 0
        m_hot_total = 0
        if len(m_cold) >= 2:
            m_cold_total = m_cold[-1].reading_value - m_cold[0].reading_value
            m_cold_total = max(0, m_cold_total)
        if len(m_hot) >= 2:
            m_hot_total = m_hot[-1].reading_value - m_hot[0].reading_value
            m_hot_total = max(0, m_hot_total)
        
        monthly_data.append({
            'month': m_start.strftime('%Y-%m'),
            'cold': round(m_cold_total, 2),
            'hot': round(m_hot_total, 2)
        })
    
    # ===== 4. 环比计算 =====
    change_pct = None
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=(end - start).days)
    
    prev_cold = MeterReading.query.filter(
        MeterReading.room_id == room_id,
        MeterReading.resource_type == 'cold_water',
        MeterReading.reading_date >= prev_start,
        MeterReading.reading_date <= prev_end,
        MeterReading.reading_value.isnot(None)
    ).order_by(MeterReading.reading_date.asc()).all()
    prev_hot = MeterReading.query.filter(
        MeterReading.room_id == room_id,
        MeterReading.resource_type == 'hot_water',
        MeterReading.reading_date >= prev_start,
        MeterReading.reading_date <= prev_end,
        MeterReading.reading_value.isnot(None)
    ).order_by(MeterReading.reading_date.asc()).all()
    
    prev_usage = 0
    if len(prev_cold) >= 2:
        prev_usage += prev_cold[-1].reading_value - prev_cold[0].reading_value
    if len(prev_hot) >= 2:
        prev_usage += prev_hot[-1].reading_value - prev_hot[0].reading_value
    prev_usage = max(0, prev_usage)
    
    if prev_usage > 0 and cross_usage is not None and cross_usage >= 0:
        change_pct = round((cross_usage - prev_usage) / prev_usage * 100, 1)
    elif prev_usage == 0 and cross_usage is not None and cross_usage > 0:
        change_pct = 100
    
    # ===== 5. 本月用水 =====
    month_start = today.replace(day=1)
    m_cold = MeterReading.query.filter(
        MeterReading.room_id == room_id,
        MeterReading.resource_type == 'cold_water',
        MeterReading.reading_date >= month_start,
        MeterReading.reading_date <= today
    ).order_by(MeterReading.reading_date.asc()).all()
    m_hot = MeterReading.query.filter(
        MeterReading.room_id == room_id,
        MeterReading.resource_type == 'hot_water',
        MeterReading.reading_date >= month_start,
        MeterReading.reading_date <= today
    ).order_by(MeterReading.reading_date.asc()).all()
    
    month_cold = 0
    month_hot = 0
    if len(m_cold) >= 2:
        month_cold = m_cold[-1].reading_value - m_cold[0].reading_value
        month_cold = max(0, month_cold)
    if len(m_hot) >= 2:
        month_hot = m_hot[-1].reading_value - m_hot[0].reading_value
        month_hot = max(0, month_hot)
    
    # ===== 6. 渲染模板 =====
    return render_template('water/room_detail.html',
                         room=room,
                         all_rooms=all_rooms,
                         start=start,
                         end=end,
                         period=period,
                         view=view,
                         cold_price=cold_price,
                         hot_price=hot_price,
                         cross_usage=cross_usage,
                         cross_cost=cross_cost,
                         cold_cross=round(cold_cross, 2),
                         hot_cross=round(hot_cross, 2),
                         first_info=first_info,
                         last_info=last_info,
                         change_pct=change_pct,
                         month_cold=round(month_cold, 2),
                         month_hot=round(month_hot, 2),
                         month_total=round(month_cold + month_hot, 2),
                         daily_data=daily_data,
                         monthly_data=monthly_data,
                         now=datetime.now())

# routes/water.py 追加

# ========== 水业公司对账模型（使用 ExternalBill 表） ==========
# 如果还没有 ExternalBill 表，需要创建，但 models.py 中已有定义
# resource_type 用于区分电/水

@bp.route('/reconciliation')
def reconciliation():
    """水业公司对账页面"""
    today = datetime.now().date()
    period = request.args.get('period', 'year')  # year / custom
    year = request.args.get('year', type=int, default=today.year)
    
    # 处理年份
    if period == 'year':
        start_date = datetime(year, 1, 1).date()
        end_date = datetime(year, 12, 31).date()
    else:
        start_str = request.args.get('start', f'{year}-01-01')
        end_str = request.args.get('end', f'{year}-12-31')
        start_date = datetime.strptime(start_str, '%Y-%m-%d').date()
        end_date = datetime.strptime(end_str, '%Y-%m-%d').date()
    
    # ===== 1. 获取水业公司月度账单 =====
    water_bills = ExternalBill.query.filter(
        ExternalBill.resource_type == 'water',
        ExternalBill.period_start >= start_date,
        ExternalBill.period_end <= end_date
    ).order_by(ExternalBill.period_start.asc()).all()
    
    bill_map = {}
    for bill in water_bills:
        month_key = bill.period_start.strftime('%Y-%m')
        bill_map[month_key] = {
            'id': bill.id,
            'total_usage': bill.total_usage,
            'total_amount': bill.total_amount,
            'period_start': bill.period_start,
            'period_end': bill.period_end,
            'note': bill.note
        }
    
    # ===== 2. 计算系统月度用水统计 =====
    monthly_data = []
    current = datetime(year, 1, 1).date()
    while current <= end_date:
        month_key = current.strftime('%Y-%m')
        month_start = current
        if current.month == 12:
            month_end = datetime(current.year + 1, 1, 1).date() - timedelta(days=1)
        else:
            month_end = datetime(current.year, current.month + 1, 1).date() - timedelta(days=1)
        
        # 获取该月所有房间的冷热水用量
        cold_total = 0
        hot_total = 0
        
        # 冷水
        cold_readings = MeterReading.query.filter(
            MeterReading.resource_type == 'cold_water',
            MeterReading.reading_date >= month_start,
            MeterReading.reading_date <= month_end,
            MeterReading.reading_value.isnot(None)
        ).order_by(MeterReading.reading_date.asc()).all()
        if len(cold_readings) >= 2:
            cold_total = cold_readings[-1].reading_value - cold_readings[0].reading_value
            cold_total = max(0, cold_total)
        
        # 热水
        hot_readings = MeterReading.query.filter(
            MeterReading.resource_type == 'hot_water',
            MeterReading.reading_date >= month_start,
            MeterReading.reading_date <= month_end,
            MeterReading.reading_value.isnot(None)
        ).order_by(MeterReading.reading_date.asc()).all()
        if len(hot_readings) >= 2:
            hot_total = hot_readings[-1].reading_value - hot_readings[0].reading_value
            hot_total = max(0, hot_total)
        
        system_total = round(cold_total + hot_total, 2)
        cold_total = round(cold_total, 2)
        hot_total = round(hot_total, 2)
        
        # 获取水业公司账单
        bill = bill_map.get(month_key)
        bill_usage = bill['total_usage'] if bill else None
        
        # 计算偏差
        diff = None
        diff_pct = None
        status = 'missing'
        if bill_usage is not None:
            if system_total > 0:
                diff = round(system_total - bill_usage, 2)
                diff_pct = round(diff / bill_usage * 100, 2) if bill_usage else 0
                if abs(diff_pct) > 10:
                    status = 'danger'
                elif abs(diff_pct) > 3:
                    status = 'warning'
                else:
                    status = 'normal'
            else:
                status = 'system_missing'
        
        monthly_data.append({
            'month': month_key,
            'month_label': current.strftime('%Y年%m月'),
            'bill_usage': bill_usage,
            'cold_usage': cold_total,
            'hot_usage': hot_total,
            'system_total': system_total,
            'diff': diff,
            'diff_pct': diff_pct,
            'status': status,
            'bill_id': bill['id'] if bill else None,
            'bill': bill
        })
        
        # 下个月
        if current.month == 12:
            current = datetime(current.year + 1, 1, 1).date()
        else:
            current = datetime(current.year, current.month + 1, 1).date()
    
    # ===== 3. 汇总统计 =====
    bill_total = sum(d['bill_usage'] for d in monthly_data if d['bill_usage'] is not None)
    system_total = sum(d['system_total'] for d in monthly_data)
    cold_total = sum(d['cold_usage'] for d in monthly_data)
    hot_total = sum(d['hot_usage'] for d in monthly_data)
    valid_months = sum(1 for d in monthly_data if d['bill_usage'] is not None)
    total_months = len(monthly_data)
    diff_total = round(system_total - bill_total, 2) if bill_total > 0 else None
    diff_pct_total = round(diff_total / bill_total * 100, 2) if bill_total > 0 else 0
    
    # 状态统计
    normal_count = sum(1 for d in monthly_data if d['status'] == 'normal')
    warning_count = sum(1 for d in monthly_data if d['status'] == 'warning')
    danger_count = sum(1 for d in monthly_data if d['status'] == 'danger')
    missing_count = sum(1 for d in monthly_data if d['status'] == 'missing' or d['status'] == 'system_missing')
    
    return render_template('water/reconciliation.html',
                         now=datetime.now(),
                         year=year,
                         period=period,
                         start_date=start_date,
                         end_date=end_date,
                         monthly_data=monthly_data,
                         bill_total=round(bill_total, 2),
                         system_total=round(system_total, 2),
                         cold_total=round(cold_total, 2),
                         hot_total=round(hot_total, 2),
                         diff_total=diff_total,
                         diff_pct_total=diff_pct_total,
                         valid_months=valid_months,
                         total_months=total_months,
                         normal_count=normal_count,
                         warning_count=warning_count,
                         danger_count=danger_count,
                         missing_count=missing_count)


@bp.route('/reconciliation/bill_input', methods=['GET', 'POST'])
def reconciliation_bill_input():
    """录入/编辑水业公司月度账单"""
    if request.method == 'POST':
        month_str = request.form.get('month')
        total_usage = request.form.get('total_usage', type=float)
        total_amount = request.form.get('total_amount', type=float)
        note = request.form.get('note', '')
        bill_id = request.form.get('bill_id', type=int)
        
        if not month_str or total_usage is None:
            flash('请填写完整信息', 'danger')
            return redirect(url_for('water.reconciliation_bill_input'))
        
        # 解析月份
        month_date = datetime.strptime(month_str, '%Y-%m').date()
        if month_date.month == 12:
            period_start = month_date
            period_end = datetime(month_date.year + 1, 1, 1).date() - timedelta(days=1)
        else:
            period_start = month_date
            period_end = datetime(month_date.year, month_date.month + 1, 1).date() - timedelta(days=1)
        
        if bill_id:
            # 编辑现有账单
            bill = ExternalBill.query.get(bill_id)
            if bill:
                bill.total_usage = total_usage
                bill.total_amount = total_amount
                bill.note = note
                bill.updated_at = datetime.now()
                db.session.commit()
                flash(f'{month_str} 水业公司账单已更新', 'success')
        else:
            # 检查是否已存在
            existing = ExternalBill.query.filter(
                ExternalBill.resource_type == 'water',
                ExternalBill.period_start == period_start,
                ExternalBill.period_end == period_end
            ).first()
            if existing:
                flash(f'{month_str} 账单已存在，请编辑', 'warning')
                return redirect(url_for('water.reconciliation_bill_input', edit=existing.id))
            
            # 创建新账单
            bill = ExternalBill(
                resource_type='water',
                period_start=period_start,
                period_end=period_end,
                total_usage=total_usage,
                total_amount=total_amount,
                note=note
            )
            db.session.add(bill)
            db.session.commit()
            flash(f'{month_str} 水业公司账单已录入', 'success')
        
        return redirect(url_for('water.reconciliation'))
    
    # GET 请求：显示表单
    edit_id = request.args.get('edit', type=int)
    edit_bill = None
    if edit_id:
        edit_bill = ExternalBill.query.get(edit_id)
    
    # 预填月份
    prefill_month = request.args.get('month')
    if prefill_month:
        try:
            datetime.strptime(prefill_month, '%Y-%m')
        except ValueError:
            prefill_month = datetime.now().strftime('%Y-%m')
    else:
        prefill_month = datetime.now().strftime('%Y-%m')
    
    return render_template('water/bill_input.html',
                         edit_bill=edit_bill,
                         prefill_month=prefill_month)


@bp.route('/reconciliation/bill_delete/<int:bill_id>', methods=['POST'])
def reconciliation_bill_delete(bill_id):
    """删除水业公司账单"""
    bill = ExternalBill.query.get_or_404(bill_id)
    month_label = bill.period_start.strftime('%Y-%m')
    db.session.delete(bill)
    db.session.commit()
    flash(f'{month_label} 账单已删除', 'success')
    return redirect(url_for('water.reconciliation'))


@bp.route('/reconciliation/api/month_detail/<month_str>')
def reconciliation_month_detail(month_str):
    """API：获取某月详细对账数据（下钻）"""
    month_date = datetime.strptime(month_str, '%Y-%m').date()
    month_start = month_date
    if month_date.month == 12:
        month_end = datetime(month_date.year + 1, 1, 1).date() - timedelta(days=1)
    else:
        month_end = datetime(month_date.year, month_date.month + 1, 1).date() - timedelta(days=1)
    
    # 获取该月所有房间的冷热水用量
    rooms = Room.query.filter_by(status='active').all()
    room_details = []
    cold_total = 0
    hot_total = 0
    
    for room in rooms:
        cold = MeterReading.query.filter(
            MeterReading.room_id == room.id,
            MeterReading.resource_type == 'cold_water',
            MeterReading.reading_date >= month_start,
            MeterReading.reading_date <= month_end,
            MeterReading.reading_value.isnot(None)
        ).order_by(MeterReading.reading_date.asc()).all()
        hot = MeterReading.query.filter(
            MeterReading.room_id == room.id,
            MeterReading.resource_type == 'hot_water',
            MeterReading.reading_date >= month_start,
            MeterReading.reading_date <= month_end,
            MeterReading.reading_value.isnot(None)
        ).order_by(MeterReading.reading_date.asc()).all()
        
        cold_usage = 0
        hot_usage = 0
        if len(cold) >= 2:
            cold_usage = cold[-1].reading_value - cold[0].reading_value
            cold_usage = max(0, cold_usage)
        if len(hot) >= 2:
            hot_usage = hot[-1].reading_value - hot[0].reading_value
            hot_usage = max(0, hot_usage)
        
        cold_total += cold_usage
        hot_total += hot_usage
        
        room_details.append({
            'room_id': room.id,
            'room_name': room.name,
            'floor': room.floor,
            'room_type': room.room_type,
            'cold_usage': round(cold_usage, 2),
            'hot_usage': round(hot_usage, 2),
            'total': round(cold_usage + hot_usage, 2)
        })
    
    # 获取水业公司账单
    bill = ExternalBill.query.filter(
        ExternalBill.resource_type == 'water',
        ExternalBill.period_start == month_start,
        ExternalBill.period_end == month_end
    ).first()
    
    return jsonify({
        'month': month_str,
        'bill_usage': bill.total_usage if bill else None,
        'system_total': round(cold_total + hot_total, 2),
        'cold_total': round(cold_total, 2),
        'hot_total': round(hot_total, 2),
        'rooms': room_details
    })