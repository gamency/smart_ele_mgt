# routes/water.py
from flask import Blueprint, request, jsonify, render_template
from models import db, Room, Meter, MeterReading, DailyStat, SystemConfig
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
    
    # 处理时间周期
    if period == 'today':
        start = today
        end = today
    elif period == 'week':
        start = today - timedelta(days=today.weekday())
        end = today
    elif period == 'month':
        start = today.replace(day=1)
        end = today
    elif period == 'last_month':
        last_month = today.replace(day=1) - timedelta(days=1)
        start = last_month.replace(day=1)
        end = last_month
    else:
        start_str = request.args.get('start', today.replace(day=1).strftime('%Y-%m-%d'))
        end_str = request.args.get('end', today.strftime('%Y-%m-%d'))
        start = datetime.strptime(start_str, '%Y-%m-%d').date()
        end = datetime.strptime(end_str, '%Y-%m-%d').date()
    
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