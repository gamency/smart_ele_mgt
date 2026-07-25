# routes/financial.py
from flask import Blueprint, request, jsonify, render_template
from models import db, Room, TenancyRecord, RentBill, PaymentRecord, RentBill, PaymentRecord, PublicExpense
from datetime import datetime, timedelta
from sqlalchemy import func, and_, or_

bp = Blueprint('financial', __name__, url_prefix='/financial')


# ========== 页面路由 ==========
@bp.route('/')
def index():
    """财务对账总览页面"""
    return render_template('financial/index.html', now=datetime.now())


# ========== API：年度/月度总览 ==========
@bp.route('/api/overview')
def api_overview():
    """获取财务对账总览数据"""
    year = request.args.get('year', type=int, default=datetime.now().year)
    month = request.args.get('month', type=int)  # 可选，按月过滤
    
    # 构建查询条件
    bill_query = RentBill.query
    payment_query = PaymentRecord.query
    
    if month:
        # 按月查询
        start_date = datetime(year, month, 1).date()
        end_date = datetime(year, month, 28).date()  # 简化
        bill_query = bill_query.filter(
            RentBill.period_start >= start_date,
            RentBill.period_end <= end_date
        )
        payment_query = payment_query.filter(
            PaymentRecord.payment_date >= start_date,
            PaymentRecord.payment_date <= end_date
        )
    else:
        # 按年查询
        start_date = datetime(year, 1, 1).date()
        end_date = datetime(year, 12, 31).date()
        bill_query = bill_query.filter(
            RentBill.period_start >= start_date,
            RentBill.period_end <= end_date
        )
        payment_query = payment_query.filter(
            PaymentRecord.payment_date >= start_date,
            PaymentRecord.payment_date <= end_date
        )
    
    # 统计应收
    total_rent = bill_query.with_entities(func.sum(RentBill.rent_amount)).scalar() or 0
    total_electricity = bill_query.with_entities(func.sum(RentBill.electricity_amount)).scalar() or 0
    total_cold_water = bill_query.with_entities(func.sum(RentBill.cold_water_amount)).scalar() or 0
    total_hot_water = bill_query.with_entities(func.sum(RentBill.hot_water_amount)).scalar() or 0
    total_public_share = bill_query.with_entities(func.sum(RentBill.public_share_amount)).scalar() or 0
    total_other = bill_query.with_entities(func.sum(RentBill.other_amount)).scalar() or 0
    total_receivable = total_rent + total_electricity + total_cold_water + total_hot_water + total_public_share + total_other
    
    # 统计实收
    total_received = payment_query.with_entities(func.sum(PaymentRecord.amount)).scalar() or 0
    
    # 计算缺口
    gap = total_receivable - total_received
    
    # 统计逾期（截止今天，状态为 pending 且 period_end < today）
    today = datetime.now().date()
    overdue_bills = RentBill.query.filter(
        RentBill.status.in_(['pending', 'partial']),
        RentBill.period_end < today
    ).count()
    
    # 按房间汇总（用于下钻）
    room_summary = db.session.query(
        Room.id,
        Room.name,
        func.sum(RentBill.rent_amount).label('rent'),
        func.sum(RentBill.electricity_amount).label('electricity'),
        func.sum(RentBill.cold_water_amount).label('cold_water'),
        func.sum(RentBill.hot_water_amount).label('hot_water'),
        func.sum(RentBill.total_amount).label('total_receivable'),
        func.coalesce(func.sum(PaymentRecord.amount), 0).label('total_received')
    ).join(RentBill, Room.id == RentBill.room_id)\
     .outerjoin(PaymentRecord, RentBill.id == PaymentRecord.bill_id)\
     .filter(RentBill.period_start >= start_date, RentBill.period_end <= end_date)\
     .group_by(Room.id, Room.name)\
     .all()
    
    room_details = []
    for r in room_summary:
        gap_room = (r.total_receivable or 0) - (r.total_received or 0)
        room_details.append({
            'room_id': r.id,
            'room_name': r.name,
            'total_receivable': round(r.total_receivable or 0, 2),
            'total_received': round(r.total_received or 0, 2),
            'gap': round(gap_room, 2),
            'status': 'overdue' if gap_room > 0 else 'settled'
        })
    
    # 按月趋势（用于图表）
    monthly_trend = db.session.query(
        func.strftime('%Y-%m', RentBill.period_start).label('month'),
        func.sum(RentBill.total_amount).label('receivable'),
        func.coalesce(func.sum(PaymentRecord.amount), 0).label('received')
    ).outerjoin(PaymentRecord, RentBill.id == PaymentRecord.bill_id)\
     .filter(RentBill.period_start >= start_date, RentBill.period_end <= end_date)\
     .group_by('month')\
     .order_by('month')\
     .all()
    
    trend = [{
        'month': t.month,
        'receivable': round(t.receivable or 0, 2),
        'received': round(t.received or 0, 2)
    } for t in monthly_trend]
    
    return jsonify({
        'year': year,
        'month': month,
        'total_receivable': round(total_receivable, 2),
        'total_received': round(total_received, 2),
        'gap': round(gap, 2),
        'overdue_count': overdue_bills,
        'room_details': room_details,
        'trend': trend
    })


# ========== API：缺口明细（下钻） ==========
@bp.route('/api/breakdown')
def api_breakdown():
    """获取缺口明细（按房间/月份）"""
    room_id = request.args.get('room_id', type=int)
    month = request.args.get('month')  # 格式：2026-07
    
    query = RentBill.query
    
    if room_id:
        query = query.filter(RentBill.room_id == room_id)
    if month:
        query = query.filter(RentBill.bill_month == month)
    
    # 只显示未结清的账单（有缺口）
    bills = query.filter(RentBill.status.in_(['pending', 'partial'])).all()
    
    result = []
    for bill in bills:
        # 计算已收金额
        paid = sum(p.amount for p in bill.payment_records)
        gap = bill.total_amount - paid
        if gap > 0.01:
            result.append({
                'bill_id': bill.id,
                'room_name': bill.room.name,
                'bill_month': bill.bill_month,
                'total_amount': round(bill.total_amount, 2),
                'paid': round(paid, 2),
                'gap': round(gap, 2),
                'status': bill.status,
                'days_overdue': (datetime.now().date() - bill.period_end).days if bill.period_end < datetime.now().date() else 0
            })
    
    return jsonify(result)

# routes/financial.py（追加）

# @bp.route('/overview')
# def overview():
#     """财务管理概览页面"""
#     today = datetime.now().date()
#     month_start = today.replace(day=1)
    
#     # 统计当月数据
#     bills = RentBill.query.filter(
#         RentBill.period_start >= month_start,
#         RentBill.period_end <= today
#     ).all()
    
#     total_receivable = sum(b.total_amount for b in bills)
#     total_paid = sum(b.total_amount for b in bills if b.status == 'paid')
    
#     payments = PaymentRecord.query.filter(
#         PaymentRecord.payment_date >= month_start,
#         PaymentRecord.payment_date <= today
#     ).all()
#     total_received = sum(p.amount for p in payments)
    
#     public_expenses = PublicExpense.query.filter(
#         PublicExpense.expense_date >= month_start,
#         PublicExpense.expense_date <= today
#     ).all()
#     total_public = sum(e.amount for e in public_expenses)
    
#     overdue_count = RentBill.query.filter(
#         RentBill.status.in_(['pending', 'partial']),
#         RentBill.period_end < today
#     ).count()
    
#     return render_template('financial/overview.html',
#                          total_receivable=round(total_receivable, 2),
#                          total_received=round(total_received, 2),
#                          total_public=round(total_public, 2),
#                          bill_count=len(bills),
#                          overdue_count=overdue_count,
#                          now=datetime.now())

@bp.route('/overview')
def overview():
    """财务管理概览页面"""
    today = datetime.now().date()
    month_start = today.replace(day=1)
    
    # 统计当月数据
    bills = RentBill.query.filter(
        RentBill.period_start >= month_start,
        RentBill.period_end <= today
    ).all()
    total_receivable = sum(b.total_amount for b in bills)
    
    payments = PaymentRecord.query.filter(
        PaymentRecord.payment_date >= month_start,
        PaymentRecord.payment_date <= today
    ).all()
    total_received = sum(p.amount for p in payments)
    
    public_expenses = PublicExpense.query.filter(
        PublicExpense.expense_date >= month_start,
        PublicExpense.expense_date <= today
    ).all()
    total_public = sum(e.amount for e in public_expenses)
    
    overdue_count = RentBill.query.filter(
        RentBill.status.in_(['pending', 'partial']),
        RentBill.period_end < today
    ).count()
    
    return render_template('financial/overview.html',
                         total_receivable=round(total_receivable, 2),
                         total_received=round(total_received, 2),
                         total_public=round(total_public, 2),
                         bill_count=len(bills),
                         overdue_count=overdue_count,
                         now=datetime.now())