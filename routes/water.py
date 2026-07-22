# routes/water.py
from flask import Blueprint, render_template
from models import db, Room, MeterReading
from datetime import datetime, timedelta
from sqlalchemy import func

bp = Blueprint('water', __name__, url_prefix='/water')

@bp.route('/')
def index():
    """水费管理概览页面"""
    today = datetime.now().date()
    month_start = today.replace(day=1)
    
    # 本月用水统计（从 MeterReading 计算）
    cold_usage = db.session.query(func.sum(MeterReading.reading_value)).filter(
        MeterReading.resource_type == 'cold_water',
        MeterReading.reading_date >= month_start,
        MeterReading.reading_date <= today
    ).scalar() or 0
    
    hot_usage = db.session.query(func.sum(MeterReading.reading_value)).filter(
        MeterReading.resource_type == 'hot_water',
        MeterReading.reading_date >= month_start,
        MeterReading.reading_date <= today
    ).scalar() or 0
    
    # 水表数量
    meter_count = Meter.query.filter(
        Meter.resource_type.in_(['cold_water', 'hot_water'])
    ).count()
    
    return render_template('water/index.html',
                         cold_usage=round(cold_usage, 2),
                         hot_usage=round(hot_usage, 2),
                         total_usage=round(cold_usage + hot_usage, 2),
                         meter_count=meter_count,
                         now=datetime.now())