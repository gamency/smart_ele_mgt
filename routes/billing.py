# routes/billing.py
from flask import Blueprint, request, jsonify, render_template, redirect, url_for, flash, session
from models import db, Room, TenancyRecord, RentBill, PaymentRecord, MeterReading, Meter, PublicExpense, RepairExpense
from datetime import datetime, timedelta
from sqlalchemy import func, and_, or_
import calendar

bp = Blueprint('billing', __name__, url_prefix='/billing')

# ========== 辅助函数 ==========
def get_period_dates(period, year=None, month=None):
    """获取自然月或自定义期间的起止日期"""
    today = datetime.now().date()
    if period == 'month' and year and month:
        start = datetime(year, month, 1).date()
        if month == 12:
            end = datetime(year + 1, 1, 1).date() - timedelta(days=1)
        else:
            end = datetime(year, month + 1, 1).date() - timedelta(days=1)
        return start, end
    elif period == 'custom':
        # 从请求参数获取
        pass
    else:
        # 默认本月
        start = today.replace(day=1)
        if today.month == 12:
            end = datetime(today.year + 1, 1, 1).date() - timedelta(days=1)
        else:
            end = datetime(today.year, today.month + 1, 1).date() - timedelta(days=1)
        return start, end

def get_billing_stats(start_date, end_date):
    """获取账单统计"""
    # 应收
    bills = RentBill.query.filter(
        RentBill.period_start >= start_date,
        RentBill.period_end <= end_date
    ).all()
    total_receivable = sum(b.total_amount for b in bills)
    bill_count = len(bills)
    
    # 已收
    payments = PaymentRecord.query.filter(
        PaymentRecord.payment_date >= start_date,
        PaymentRecord.payment_date <= end_date
    ).all()
    total_received = sum(p.amount for p in payments)
    
    # 逾期
    overdue_bills = RentBill.query.filter(
        RentBill.status.in_(['pending', 'partial']),
        RentBill.period_end < datetime.now().date()
    ).count()
    
    # 支出（公共+维修）
    public_expenses = PublicExpense.query.filter(
        PublicExpense.expense_date >= start_date,
        PublicExpense.expense_date <= end_date
    ).all()
    total_public = sum(e.amount for e in public_expenses)
    
    repair_expenses = RepairExpense.query.filter(
        RepairExpense.repair_date >= start_date,
        RepairExpense.repair_date <= end_date,
        RepairExpense.cost_owner == 'landlord'
    ).all()
    total_repair = sum(r.amount for r in repair_expenses)
    
    total_expense = total_public + total_repair
    net_income = total_received - total_expense
    
    return {
        'total_receivable': round(total_receivable, 2),
        'total_received': round(total_received, 2),
        'bill_count': bill_count,
        'overdue_count': overdue_bills,
        'total_expense': round(total_expense, 2),
        'net_income': round(net_income, 2),
    }

# ========== 账务概览 ==========
@bp.route('/overview')
def overview():
    """账务管理概览页面"""
    today = datetime.now().date()
    # 默认本月
    year = request.args.get('year', type=int, default=today.year)
    month = request.args.get('month', type=int, default=today.month)
    status_filter = request.args.get('status', 'all')
    room_id = request.args.get('room_id', type=int)
    view_mode = request.args.get('view', 'list')  # list / tenancy
    
    start_date, end_date = get_period_dates('month', year, month)
    
    # ===== 统计卡片 =====
    stats = get_billing_stats(start_date, end_date)
    
    # ===== 账单列表 =====
    query = RentBill.query.filter(
        RentBill.period_start >= start_date,
        RentBill.period_end <= end_date
    )
    if room_id:
        query = query.filter(RentBill.room_id == room_id)
    if status_filter == 'pending':
        query = query.filter(RentBill.status == 'pending')
    elif status_filter == 'paid':
        query = query.filter(RentBill.status == 'paid')
    elif status_filter == 'partial':
        query = query.filter(RentBill.status == 'partial')
    elif status_filter == 'overdue':
        query = query.filter(
            RentBill.status.in_(['pending', 'partial']),
            RentBill.period_end < today
        )
    
    bills = query.order_by(RentBill.period_start.desc(), RentBill.room_id.asc()).all()
    
    # 为每个账单补充已收金额
    for bill in bills:
        bill.paid_amount = sum(p.amount for p in bill.payment_records)
        bill.balance = bill.total_amount - bill.paid_amount
        if bill.period_end < today and bill.status in ['pending', 'partial']:
            bill.days_overdue = (today - bill.period_end).days
        else:
            bill.days_overdue = 0
    
    # ===== 按租约视图（所有活跃租约） =====
    tenancies = TenancyRecord.query.filter_by(status='active').order_by(TenancyRecord.start_date.desc()).all()
    
    # ===== 房间列表（用于筛选） =====
    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
    
    # ===== 年份和月份列表 =====
    years = list(range(today.year - 2, today.year + 1))
    months = list(range(1, 13))
    
    return render_template('billing/overview.html',
                         now=datetime.now(),
                         year=year,
                         month=month,
                         start_date=start_date,
                         end_date=end_date,
                         stats=stats,
                         bills=bills,
                         tenancies=tenancies,
                         rooms=rooms,
                         status_filter=status_filter,
                         room_id=room_id,
                         view_mode=view_mode,
                         years=years,
                         months=months,
                          **stats)

# ========== API：统计卡片数据 ==========
@bp.route('/api/stats')
def api_stats():
    year = request.args.get('year', type=int)
    month = request.args.get('month', type=int)
    if year and month:
        start, end = get_period_dates('month', year, month)
    else:
        today = datetime.now().date()
        start = today.replace(day=1)
        if today.month == 12:
            end = datetime(today.year + 1, 1, 1).date() - timedelta(days=1)
        else:
            end = datetime(today.year, today.month + 1, 1).date() - timedelta(days=1)
    stats = get_billing_stats(start, end)
    return jsonify(stats)

# ========== API：账单列表（支持筛选） ==========
@bp.route('/api/bills')
def api_bills():
    today = datetime.now().date()
    year = request.args.get('year', type=int, default=today.year)
    month = request.args.get('month', type=int, default=today.month)
    status_filter = request.args.get('status', 'all')
    room_id = request.args.get('room_id', type=int)
    
    start_date, end_date = get_period_dates('month', year, month)
    query = RentBill.query.filter(
        RentBill.period_start >= start_date,
        RentBill.period_end <= end_date
    )
    if room_id:
        query = query.filter(RentBill.room_id == room_id)
    if status_filter == 'pending':
        query = query.filter(RentBill.status == 'pending')
    elif status_filter == 'paid':
        query = query.filter(RentBill.status == 'paid')
    elif status_filter == 'partial':
        query = query.filter(RentBill.status == 'partial')
    elif status_filter == 'overdue':
        query = query.filter(
            RentBill.status.in_(['pending', 'partial']),
            RentBill.period_end < today
        )
    
    bills = query.order_by(RentBill.period_start.desc(), RentBill.room_id.asc()).all()
    
    result = []
    for bill in bills:
        paid = sum(p.amount for p in bill.payment_records)
        result.append({
            'id': bill.id,
            'room_name': bill.room.name,
            'tenant_name': bill.tenancy.tenant_name if bill.tenancy else '',
            'period_start': bill.period_start.strftime('%Y-%m-%d'),
            'period_end': bill.period_end.strftime('%Y-%m-%d'),
            'total_amount': bill.total_amount,
            'paid_amount': paid,
            'balance': bill.total_amount - paid,
            'status': bill.status,
            'days_overdue': (today - bill.period_end).days if bill.period_end < today and bill.status in ['pending', 'partial'] else 0
        })
    return jsonify(result)

# ========== API：账单详情 ==========
@bp.route('/api/bill/<int:bill_id>')
def api_bill_detail(bill_id):
    bill = RentBill.query.get_or_404(bill_id)
    paid = sum(p.amount for p in bill.payment_records)
    payments = [{
        'date': p.payment_date.strftime('%Y-%m-%d'),
        'amount': p.amount,
        'method': p.payment_method,
        'note': p.note
    } for p in bill.payment_records]
    
    return jsonify({
        'id': bill.id,
        'room_name': bill.room.name,
        'tenant_name': bill.tenancy.tenant_name if bill.tenancy else '',
        'period_start': bill.period_start.strftime('%Y-%m-%d'),
        'period_end': bill.period_end.strftime('%Y-%m-%d'),
        'rent_amount': bill.rent_amount,
        'electricity_amount': bill.electricity_amount,
        'cold_water_amount': bill.cold_water_amount,
        'hot_water_amount': bill.hot_water_amount,
        'public_share_amount': bill.public_share_amount,
        'other_amount': bill.other_amount,
        'total_amount': bill.total_amount,
        'paid_amount': paid,
        'balance': bill.total_amount - paid,
        'status': bill.status,
        'payments': payments,
        'days_overdue': (datetime.now().date() - bill.period_end).days if bill.period_end < datetime.now().date() and bill.status in ['pending', 'partial'] else 0
    })

# ========== 标记已收（API） ==========
@bp.route('/api/mark_paid/<int:bill_id>', methods=['POST'])
def api_mark_paid(bill_id):
    bill = RentBill.query.get_or_404(bill_id)
    data = request.get_json()
    amount = data.get('amount')
    if amount is None or amount <= 0:
        return jsonify({'error': '无效金额'}), 400
    
    paid = sum(p.amount for p in bill.payment_records)
    balance = bill.total_amount - paid
    
    if amount > balance:
        return jsonify({'error': '金额超过余额'}), 400
    
    # 创建收款记录
    payment = PaymentRecord(
        room_id=bill.room_id,
        bill_id=bill.id,
        tenancy_id=bill.tenancy_id,
        amount=amount,
        payment_date=datetime.now().date(),
        payment_method=data.get('method', 'manual'),
        note=data.get('note', '')
    )
    db.session.add(payment)
    
    # 更新账单状态
    new_paid = paid + amount
    if new_paid >= bill.total_amount:
        bill.status = 'paid'
    else:
        bill.status = 'partial'
    bill.updated_at = datetime.now()
    db.session.commit()
    
    return jsonify({'status': 'ok', 'new_status': bill.status})

# ========== 生成账单（手动触发） ==========
@bp.route('/generate', methods=['POST'])
def generate():
    year = request.form.get('year', type=int)
    month = request.form.get('month', type=int)
    if not year or not month:
        today = datetime.now().date()
        year = today.year
        month = today.month
    
    # 调用现有 generate_bills_for_month 函数（需在 utils/billing.py 中实现）
    from utils.billing import generate_bills_for_month
    count = generate_bills_for_month(year, month)
    
    flash(f'已生成 {count} 条账单（{year}-{month:02d}）', 'success')
    return redirect(url_for('billing.overview', year=year, month=month))

# ========== 原有路由保留（兼容） ==========
@bp.route('/')
def index():
    # 重定向到新概览
    return redirect(url_for('billing.overview'))

@bp.route('/<int:bill_id>')
def detail(bill_id):
    # 保留原有详情页，但也可以通过 API 弹窗查看，此处可保留或重定向到概览
    bill = RentBill.query.get_or_404(bill_id)
    return render_template('billing/detail.html', bill=bill)

@bp.route('/<int:bill_id>/mark_paid', methods=['POST'])
def mark_paid(bill_id):
    # 保留原有标记已收（兼容旧链接）
    bill = RentBill.query.get_or_404(bill_id)
    bill.status = 'paid'
    bill.updated_at = datetime.now()
    payment = PaymentRecord(
        room_id=bill.room_id,
        bill_id=bill.id,
        tenancy_id=bill.tenancy_id,
        amount=bill.total_amount,
        payment_date=datetime.now().date(),
        payment_method='manual',
        note='系统标记已收'
    )
    db.session.add(payment)
    db.session.commit()
    flash('账单已标记为已收', 'success')
    return redirect(url_for('billing.overview'))

@bp.route('/<int:bill_id>/partial_paid', methods=['POST'])
def partial_paid(bill_id):
    # 保留原有部分收款
    bill = RentBill.query.get_or_404(bill_id)
    amount = request.form.get('amount', type=float)
    if not amount or amount <= 0:
        flash('请输入有效金额', 'danger')
        return redirect(url_for('billing.detail', bill_id=bill_id))
    
    paid = sum(p.amount for p in bill.payment_records)
    if amount > bill.total_amount - paid:
        flash('金额超过余额', 'danger')
        return redirect(url_for('billing.detail', bill_id=bill_id))
    
    payment = PaymentRecord(
        room_id=bill.room_id,
        bill_id=bill.id,
        tenancy_id=bill.tenancy_id,
        amount=amount,
        payment_date=datetime.now().date(),
        payment_method='manual',
        note='部分收款'
    )
    db.session.add(payment)
    new_paid = paid + amount
    if new_paid >= bill.total_amount:
        bill.status = 'paid'
    else:
        bill.status = 'partial'
    bill.updated_at = datetime.now()
    db.session.commit()
    flash('部分收款已记录', 'success')
    return redirect(url_for('billing.overview'))