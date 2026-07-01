"""
房东仪表板路由
提供整体收支状况、出租率等关键指标
"""

from flask import render_template, request, jsonify
from datetime import datetime, date, timedelta
from models import db, Room, Lease, RentPayment, Expense, ExpenseCategory, Tenant
from utils.calc import get_building_daily_total
from . import bp

@bp.route('/')
@bp.route('/dashboard')
def dashboard():
    """房东仪表板 - 整体收支状况"""
    # 获取当前时间
    today = date.today()
    current_month = today.replace(day=1)
    last_month = (current_month - timedelta(days=1)).replace(day=1)
    
    # 房间统计
    total_rooms = Room.query.filter_by(status='active').count()
    occupied_rooms = Room.query.join(Lease).filter(
        Lease.status == 'active',
        Lease.end_date >= today
    ).distinct().count()
    
    occupancy_rate = round((occupied_rooms / total_rooms * 100) if total_rooms > 0 else 0, 1)
    
    # 本月收入统计
    rent_income = db.session.query(db.func.sum(RentPayment.amount)).filter(
        RentPayment.payment_date >= current_month,
        RentPayment.payment_date < current_month + timedelta(days=32),
        RentPayment.status == 'paid'
    ).scalar() or 0
    
    # 本月支出统计
    public_expenses = db.session.query(db.func.sum(Expense.amount)).filter(
        Expense.expense_date >= current_month,
        Expense.expense_date < current_month + timedelta(days=32),
        Expense.room_id.is_(None),  # 公共支出
        Expense.status == 'paid'
    ).scalar() or 0
    
    maintenance_expenses = db.session.query(db.func.sum(Expense.amount)).filter(
        Expense.expense_date >= current_month,
        Expense.expense_date < current_month + timedelta(days=32),
        Expense.category.has(ExpenseCategory.type == 'maintenance'),
        Expense.status == 'paid'
    ).scalar() or 0
    
    total_expense = public_expenses + maintenance_expenses
    
    # 计算净收入
    monthly_net_income = rent_income - total_expense
    
    # 获取最近7天收入趋势
    income_trend = get_income_trend(7)
    
    # 获取支出分类统计
    expense_by_category = get_expense_by_category(current_month)
    
    # 获取即将到期的租约
    expiring_leases = Lease.query.filter(
        Lease.status == 'active',
        Lease.end_date >= today,
        Lease.end_date <= today + timedelta(days=30)
    ).order_by(Lease.end_date).limit(5).all()
    
    # 获取逾期未付租金
    overdue_payments = get_overdue_payments()
    
    return render_template('landlord/dashboard.html',
        today=today,
        total_rooms=total_rooms,
        occupied_rooms=occupied_rooms,
        occupancy_rate=occupancy_rate,
        monthly_income=rent_income,
        rent_income=rent_income,
        monthly_expense=total_expense,
        public_expense=public_expenses,
        maintenance_expense=maintenance_expenses,
        monthly_net_income=monthly_net_income,
        income_trend=income_trend,
        expense_by_category=expense_by_category,
        expiring_leases=expiring_leases,
        overdue_payments=overdue_payments
    )

@bp.route('/api/income-trend')
def api_income_trend():
    """获取收入趋势数据API"""
    days = request.args.get('days', 30, type=int)
    trend_data = get_income_trend(days)
    return jsonify(trend_data)

@bp.route('/api/expense-analysis')
def api_expense_analysis():
    """获取支出分析数据API"""
    months = request.args.get('months', 6, type=int)
    analysis_data = get_expense_analysis(months)
    return jsonify(analysis_data)

@bp.route('/api/occupancy-stats')
def api_occupancy_stats():
    """获取出租率统计数据API"""
    months = request.args.get('months', 12, type=int)
    stats_data = get_occupancy_stats(months)
    return jsonify(stats_data)

def get_income_trend(days=30):
    """获取收入趋势数据"""
    end_date = date.today()
    start_date = end_date - timedelta(days=days-1)
    
    trend_data = []
    current_date = start_date
    
    while current_date <= end_date:
        daily_income = db.session.query(db.func.sum(RentPayment.amount)).filter(
            RentPayment.payment_date == current_date,
            RentPayment.status == 'paid'
        ).scalar() or 0
        
        trend_data.append({
            'date': current_date.strftime('%Y-%m-%d'),
            'income': float(daily_income)
        })
        
        current_date += timedelta(days=1)
    
    return trend_data

def get_expense_by_category(month_date):
    """获取指定月份的支出分类统计"""
    next_month = month_date.replace(day=28) + timedelta(days=4)
    next_month = next_month.replace(day=1)
    
    result = db.session.query(
        ExpenseCategory.name,
        ExpenseCategory.type,
        db.func.sum(Expense.amount).label('total')
    ).join(Expense).filter(
        Expense.expense_date >= month_date,
        Expense.expense_date < next_month,
        Expense.status == 'paid'
    ).group_by(ExpenseCategory.id).all()
    
    return [
        {
            'category': row.name,
            'type': row.type,
            'amount': float(row.total) if row.total else 0
        }
        for row in result
    ]

def get_expense_analysis(months=6):
    """获取支出分析数据"""
    end_date = date.today().replace(day=1)
    start_date = (end_date - timedelta(days=1)).replace(day=1)
    for _ in range(months-1):
        start_date = (start_date - timedelta(days=1)).replace(day=1)
    
    analysis = {
        'months': [],
        'public': [],
        'maintenance': [],
        'fixed': [],
        'other': []
    }
    
    current = start_date
    while current <= end_date:
        month_str = current.strftime('%Y-%m')
        next_month = current.replace(day=28) + timedelta(days=4)
        next_month = next_month.replace(day=1)
        
        # 查询各类支出
        for expense_type in ['public', 'maintenance', 'fixed', 'other']:
            total = db.session.query(db.func.sum(Expense.amount)).join(ExpenseCategory).filter(
                Expense.expense_date >= current,
                Expense.expense_date < next_month,
                Expense.status == 'paid',
                ExpenseCategory.type == expense_type
            ).scalar() or 0
            
            analysis[expense_type].append(float(total))
        
        analysis['months'].append(month_str)
        current = next_month
    
    return analysis

def get_occupancy_stats(months=12):
    """获取出租率统计数据"""
    end_date = date.today().replace(day=1)
    start_date = (end_date - timedelta(days=1)).replace(day=1)
    for _ in range(months-1):
        start_date = (start_date - timedelta(days=1)).replace(day=1)
    
    stats = {
        'months': [],
        'occupancy_rates': [],
        'rent_income': []
    }
    
    current = start_date
    while current <= end_date:
        month_str = current.strftime('%Y-%m')
        next_month = current.replace(day=28) + timedelta(days=4)
        next_month = next_month.replace(day=1)
        
        # 计算该月平均出租率（简化：使用月末数据）
        month_end = next_month - timedelta(days=1)
        
        total_rooms = Room.query.filter(
            Room.status == 'active',
            Room.created_at <= month_end
        ).count()
        
        occupied_rooms = db.session.query(db.func.count(db.distinct(Lease.room_id))).filter(
            Lease.status == 'active',
            Lease.start_date <= month_end,
            Lease.end_date >= month_end
        ).scalar() or 0
        
        occupancy_rate = round((occupied_rooms / total_rooms * 100) if total_rooms > 0 else 0, 1)
        
        # 计算该月租金收入
        rent_income = db.session.query(db.func.sum(RentPayment.amount)).filter(
            RentPayment.payment_date >= current,
            RentPayment.payment_date < next_month,
            RentPayment.status == 'paid'
        ).scalar() or 0
        
        stats['months'].append(month_str)
        stats['occupancy_rates'].append(occupancy_rate)
        stats['rent_income'].append(float(rent_income))
        
        current = next_month
    
    return stats

def get_overdue_payments():
    """获取逾期未付租金"""
    today = date.today()
    
    # 查找所有活跃租约
    active_leases = Lease.query.filter_by(status='active').all()
    
    overdue_list = []
    for lease in active_leases:
        # 检查本月租金是否已支付
        current_month = today.replace(day=1)
        paid = RentPayment.query.filter(
            RentPayment.lease_id == lease.id,
            RentPayment.period_start == current_month,
            RentPayment.status == 'paid'
        ).first()
        
        if not paid and today.day > lease.payment_day + 3:  # 超过支付日3天
            overdue_days = today.day - lease.payment_day - 3
            late_fee = lease.rent_amount * lease.late_fee_rate * overdue_days
            
            overdue_list.append({
                'lease': lease,
                'tenant': lease.tenant,
                'room': lease.room,
                'amount': lease.rent_amount,
                'overdue_days': overdue_days,
                'late_fee': late_fee,
                'total_due': lease.rent_amount + late_fee
            })
    
    return overdue_list
