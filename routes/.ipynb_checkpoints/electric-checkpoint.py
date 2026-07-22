# routes/electric.py
from flask import Blueprint, render_template
from models import db, Room, DailyStat, RentBill, PaymentRecord
from datetime import datetime, timedelta
from sqlalchemy import func

bp = Blueprint('electric', __name__, url_prefix='/electric')

@bp.route('/')
def index():
    """电费管理概览页面"""
    today = datetime.now().date()
    month_start = today.replace(day=1)
    
    # 本月用电统计
    total_usage = db.session.query(func.sum(DailyStat.total_kwh)).filter(
        DailyStat.stat_date >= month_start,
        DailyStat.stat_date <= today
    ).scalar() or 0
    
    # 本月电费
    total_cost = db.session.query(func.sum(DailyStat.total_cost)).filter(
        DailyStat.stat_date >= month_start,
        DailyStat.stat_date <= today
    ).scalar() or 0
    
    # 房间数
    room_count = Room.query.filter_by(status='active').count()
    
    # 本月账单数
    bill_count = RentBill.query.filter(
        RentBill.period_start >= month_start,
        RentBill.period_end <= today
    ).count()
    
    # 待对账天数（供电局未录入）
    # 这里简化处理，实际可以查 power_company_daily
    
    return render_template('electric/index.html',
                         total_usage=round(total_usage, 2),
                         total_cost=round(total_cost, 2),
                         room_count=room_count,
                         bill_count=bill_count,
                         now=datetime.now())