# routes/financial.py
from flask import Blueprint, request, jsonify, render_template
from models import db, Room, TenancyRecord, RentBill, PaymentRecord, PublicExpense
from datetime import datetime, timedelta
from sqlalchemy import func, and_, or_
import calendar

bp = Blueprint('financial', __name__, url_prefix='/financial')


# ========== 页面路由 ==========
@bp.route('/')
def index():
    """财务对账总览页面"""
    return render_template('financial/overview.html', now=datetime.now())


# ========== API：年度/月度总览（修复 end_date bug + 增加 overdue_total） ==========
@bp.route('/api/overview')
def api_overview():
    year = request.args.get('year', type=int, default=datetime.now().year)
    month = request.args.get('month', type=int)  # 可选，不传则统计全年
    
    if month:
        # 按月查询
        _, last_day = calendar.monthrange(year, month)
        start_date = datetime(year, month, 1).date()
        end_date = datetime(year, month, last_day).date()
        bill_query = RentBill.query.filter(
            RentBill.period_start >= start_date,
            RentBill.period_end <= end_date
        )
        payment_query = PaymentRecord.query.filter(
            PaymentRecord.payment_date >= start_date,
            PaymentRecord.payment_date <= end_date
        )
    else:
        # ===== 全年查询 =====
        start_date = datetime(year, 1, 1).date()
        end_date = datetime(year, 12, 31).date()
        bill_query = RentBill.query.filter(
            RentBill.period_start >= start_date,
            RentBill.period_end <= end_date
        )
        payment_query = PaymentRecord.query.filter(
            PaymentRecord.payment_date >= start_date,
            PaymentRecord.payment_date <= end_date
        )
    
    # ... 后续统计逻辑不变 ...
    
    # 统计应收
    total_rent = bill_query.with_entities(func.sum(RentBill.rent_amount)).scalar() or 0
    total_electricity = bill_query.with_entities(func.sum(RentBill.electricity_amount)).scalar() or 0
    total_cold_water = bill_query.with_entities(func.sum(RentBill.cold_water_amount)).scalar() or 0
    total_hot_water = bill_query.with_entities(func.sum(RentBill.hot_water_amount)).scalar() or 0
    total_public_share = bill_query.with_entities(func.sum(RentBill.public_share_amount)).scalar() or 0
    total_other = bill_query.with_entities(func.sum(RentBill.other_amount)).scalar() or 0
    total_receivable = total_rent + total_electricity + total_cold_water + total_hot_water + total_public_share + total_other
    
    # 统计实收（按付款时间）
    total_received = payment_query.with_entities(func.sum(PaymentRecord.amount)).scalar() or 0
    
    # 计算缺口
    gap = total_receivable - total_received
    
    # ===== 统计逾期总额（所有未结清且已逾期的账单） =====
    today = datetime.now().date()
    overdue_bills = RentBill.query.filter(
        RentBill.status.in_(['pending', 'partial']),
        RentBill.period_end < today
    ).all()
    
    overdue_total = 0
    for bill in overdue_bills:
        # ===== 修复：使用 PaymentRecord.query 而非 bill.payment_records =====
        payments = PaymentRecord.query.filter_by(bill_id=bill.id).all()
        paid = sum(p.amount for p in payments)
        overdue_total += (bill.total_amount - paid)
    
    # 逾期笔数
    overdue_count = len(overdue_bills)
    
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
    # ===== 月度趋势（补全所有月份） =====
    trend = []
    for month in range(1, 13):
        month_start = datetime(year, month, 1).date()
        if month == 12:
            month_end = datetime(year + 1, 1, 1).date() - timedelta(days=1)
        else:
            month_end = datetime(year, month + 1, 1).date() - timedelta(days=1)
    
        # 查询该月的账单
        month_bills = RentBill.query.filter(
            RentBill.period_start >= month_start,
            RentBill.period_start <= month_end
        ).all()
    
        receivable = sum(b.total_amount for b in month_bills)
        received = 0
        for b in month_bills:
            payments = PaymentRecord.query.filter_by(bill_id=b.id).all()
            received += sum(p.amount for p in payments)
    
        trend.append({
            'month': f"{year}-{month:02d}",
            'receivable': round(receivable, 2),
            'received': round(received, 2)
        })
    
    return jsonify({
        'year': year,
        'month': month,
        'total_receivable': round(total_receivable, 2),
        'total_received': round(total_received, 2),
        'gap': round(gap, 2),
        'overdue_count': overdue_count,
        'overdue_total': round(overdue_total, 2),  # 新增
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
        # ===== 修复：使用 PaymentRecord.query =====
        payments = PaymentRecord.query.filter_by(bill_id=bill.id).all()
        paid = sum(p.amount for p in payments)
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


# ========== API：逾期明细列表（新增） ==========
@bp.route('/api/overdue_detail')
def api_overdue_detail():
    """获取逾期明细列表（所有未结清且已逾期的账单）"""
    today = datetime.now().date()
    
    overdue_bills = RentBill.query.filter(
        RentBill.status.in_(['pending', 'partial']),
        RentBill.period_end < today
    ).order_by(RentBill.period_end.asc()).all()
    
    items = []
    total = 0
    for bill in overdue_bills:
        # ===== 修复：使用 PaymentRecord.query =====
        payments = PaymentRecord.query.filter_by(bill_id=bill.id).all()
        paid = sum(p.amount for p in payments)
        balance = bill.total_amount - paid
        if balance > 0.01:
            total += balance
            # 判断账单类型
            bill_type = '租金'
            if bill.rent_amount == 0 and bill.electricity_amount > 0:
                bill_type = '电费'
            elif bill.rent_amount == 0 and bill.cold_water_amount + bill.hot_water_amount > 0:
                bill_type = '水费'
            elif bill.rent_amount == 0 and bill.public_share_amount > 0:
                bill_type = '公共分摊'
            
            items.append({
                'room_name': bill.room.name if bill.room else '未知房间',
                'bill_month': bill.bill_month,
                'type': bill_type,
                'amount': round(balance, 2),
                'days_overdue': (today - bill.period_end).days,
                'status': bill.status
            })
    
    return jsonify({
        'items': items,
        'total_overdue': round(total, 2),
        'count': len(items)
    })


# ========== API：月度财务状态（新增，日历视图） ==========
# 替换 api_monthly_status 函数
@bp.route('/api/monthly_status')
def api_monthly_status():
    """获取全年各月财务状态（按 period_start 月份统计，与首页口径一致）"""
    year = request.args.get('year', type=int, default=datetime.now().year)
    
    result = {}
    for month in range(1, 13):
        start_date = datetime(year, month, 1).date()
        if month == 12:
            end_date = datetime(year + 1, 1, 1).date() - timedelta(days=1)
        else:
            end_date = datetime(year, month + 1, 1).date() - timedelta(days=1)
        
        # ===== 按 period_start 所在月份统计 =====
        bills = RentBill.query.filter(
            RentBill.period_start >= start_date,
            RentBill.period_start <= end_date
        ).all()
        
        receivable = sum(b.total_amount for b in bills)
        received = 0
        for b in bills:
            payments = PaymentRecord.query.filter_by(bill_id=b.id).all()
            received += sum(p.amount for p in payments)
        
        gap = receivable - received
        
        if receivable > 0 and received >= receivable - 0.01:
            status = 'settled'
        elif receivable > 0 and received > 0:
            status = 'partial'
        else:
            status = 'overdue'
        
        month_key = f"{year}-{month:02d}"
        result[month_key] = {
            'status': status,
            'receivable': round(receivable, 2),
            'received': round(received, 2),
            'gap': round(gap, 2)
        }
    
    return jsonify(result)

# ========== 页面：财务管理概览 ==========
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
    
    # ===== 修复：使用 PaymentRecord.query =====
    overdue_bills = RentBill.query.filter(
        RentBill.status.in_(['pending', 'partial']),
        RentBill.period_end < today
    ).all()
    overdue_count = len(overdue_bills)
    
    return render_template('financial/overview.html',
                         total_receivable=round(total_receivable, 2),
                         total_received=round(total_received, 2),
                         total_public=round(total_public, 2),
                         bill_count=len(bills),
                         overdue_count=overdue_count,
                         now=datetime.now())