# routes/billing.py
from flask import Blueprint, request, jsonify, render_template, redirect, url_for, flash
from models import db, Room, TenancyRecord, RentBill, PaymentRecord, MeterReading, Meter, PublicExpense, TenancyRecord
from datetime import datetime, timedelta
from sqlalchemy import func, and_
from utils.config_utils import get_cold_water_price, get_hot_water_price


bp = Blueprint('billing', __name__, url_prefix='/billing')


# ========== 工具函数：计算一个月的水电用量 ==========
def get_room_usage(room_id, resource_type, year, month):
    """
    计算某个房间在指定月份的水电用量
    返回：用量值（浮点数）
    """
    start_date = datetime(year, month, 1).date()
    if month == 12:
        end_date = datetime(year + 1, 1, 1).date()
    else:
        end_date = datetime(year, month + 1, 1).date()
    
    # 获取该房间该资源类型在区间内的最早和最晚读数
    readings = MeterReading.query.filter(
        MeterReading.room_id == room_id,
        MeterReading.resource_type == resource_type,
        MeterReading.reading_date >= start_date,
        MeterReading.reading_date < end_date
    ).order_by(MeterReading.reading_date).all()
    
    if len(readings) < 2:
        # 只有零散读数，取该月首尾读数差值
        first = readings[0] if readings else None
        last = readings[-1] if readings else None
        if first and last and first != last:
            return last.reading_value - first.reading_value
        return 0
    
    # 有多个读数，取首尾
    first_reading = readings[0]
    last_reading = readings[-1]
    return last_reading.reading_value - first_reading.reading_value


def get_room_electricity(room_id, year, month):
    """获取房间电用量（度）"""
    return get_room_usage(room_id, 'electric', year, month)


def get_room_cold_water(room_id, year, month):
    """获取房间冷水用量（吨）"""
    return get_room_usage(room_id, 'cold_water', year, month)


def get_room_hot_water(room_id, year, month):
    """获取房间热水用量（吨）"""
    return get_room_usage(room_id, 'hot_water', year, month)


def get_public_share(room_id, year, month):
    """获取公共分摊（暂未实现，返回0）"""
    # TODO: 根据公共支出配置计算分摊
    return 0


# ========== 账单生成 ==========
def generate_bill_for_tenancy(tenancy, year, month):
    """
    为单个租约生成指定月份的账单
    返回：RentBill 对象
    """
    # 检查是否已存在该月账单
    existing = RentBill.query.filter_by(
        room_id=tenancy.room_id,
        tenancy_id=tenancy.id,
        bill_month=f"{year}-{month:02d}"
    ).first()
    if existing:
        return existing
    
    start_date = datetime(year, month, 1).date()
    if month == 12:
        end_date = datetime(year + 1, 1, 1).date()
    else:
        end_date = datetime(year, month + 1, 1).date()
    
    # 检查租约是否覆盖该月份
    if tenancy.end_date and tenancy.end_date < start_date:
        return None  # 租约已结束
    
    if tenancy.start_date > end_date:
        return None  # 租约尚未开始
    
    # 计算各费用
    rent_amount = tenancy.monthly_rent
    electricity_amount = get_room_electricity(tenancy.room_id, year, month)
    cold_water_amount = get_room_cold_water(tenancy.room_id, year, month)
    hot_water_amount = get_room_hot_water(tenancy.room_id, year, month)
    public_share_amount = get_public_share(tenancy.room_id, year, month)
    
    # 从房间或系统配置获取单价（暂简化，假设单价为固定值）
    # 实际应从房间的电价配置中获取
    room = tenancy.room
    electricity_price = room.price_per_kwh if room.price_per_kwh else 1.0
    # cold_water_price = 3.5  # 默认冷水单价
    # hot_water_price = 6.0   # 默认热水单价
    # 在账单生成函数中
    cold_water_price = get_cold_water_price()
    hot_water_price = get_hot_water_price()
    
    cold_water_amount_cost = cold_water_amount * cold_water_price
    hot_water_amount_cost = hot_water_amount * hot_water_price
    
    electricity_amount_cost = electricity_amount * electricity_price
    cold_water_amount_cost = cold_water_amount * cold_water_price
    hot_water_amount_cost = hot_water_amount * hot_water_price
    
    total_amount = (rent_amount + 
                    electricity_amount_cost + 
                    cold_water_amount_cost + 
                    hot_water_amount_cost + 
                    public_share_amount)
    
    bill = RentBill(
        room_id=tenancy.room_id,
        tenancy_id=tenancy.id,
        bill_month=f"{year}-{month:02d}",
        period_start=start_date,
        period_end=end_date,
        rent_amount=rent_amount,
        electricity_amount=electricity_amount_cost,
        cold_water_amount=cold_water_amount_cost,
        hot_water_amount=hot_water_amount_cost,
        public_share_amount=public_share_amount,
        other_amount=0,
        total_amount=total_amount,
        status='pending'
    )
    db.session.add(bill)
    return bill


def generate_bills_for_month(year, month):
    """
    为所有活跃租约生成指定月份的账单
    返回：生成的账单数量
    """
    start_date = datetime(year, month, 1).date()
    end_date = datetime(year, month + 1, 1).date() if month < 12 else datetime(year+1, 1, 1).date()
    
    # 获取所有在当月有效的租约
    tenancies = TenancyRecord.query.filter(
        TenancyRecord.status == 'active',
        TenancyRecord.start_date <= end_date,
        db.or_(
            TenancyRecord.end_date.is_(None),
            TenancyRecord.end_date >= start_date
        )
    ).all()
    
    count = 0
    for tenancy in tenancies:
        bill = generate_bill_for_tenancy(tenancy, year, month)
        if bill:
            count += 1
    db.session.commit()
    return count


# ========== 页面路由 ==========
@bp.route('/')
def index():
    """账单列表"""
    year = request.args.get('year', type=int)
    month = request.args.get('month', type=int)
    room_id = request.args.get('room_id', type=int)
    
    if not year or not month:
        today = datetime.now()
        year = today.year
        month = today.month
    
    query = RentBill.query
    if room_id:
        query = query.filter(RentBill.room_id == room_id)
    query = query.filter(RentBill.bill_month == f"{year}-{month:02d}")
    
    bills = query.order_by(RentBill.room_id).all()
    rooms = Room.query.filter_by(status='active').all()
    
    return render_template('billing/index.html', 
                         bills=bills, 
                         rooms=rooms,
                         year=year, 
                         month=month,
                         room_id=room_id)


@bp.route('/generate', methods=['POST'])
def generate():
    """手动触发生成账单"""
    year = request.form.get('year', type=int)
    month = request.form.get('month', type=int)
    
    if not year or not month:
        today = datetime.now()
        year = today.year
        month = today.month
    
    count = generate_bills_for_month(year, month)
    flash(f'已生成 {count} 条账单（{year}-{month:02d}）', 'success')
    return redirect(url_for('billing.index', year=year, month=month))


@bp.route('/<int:bill_id>')
def detail(bill_id):
    """账单详情"""
    bill = RentBill.query.get_or_404(bill_id)
    return render_template('billing/detail.html', bill=bill)


@bp.route('/<int:bill_id>/mark_paid', methods=['POST'])
def mark_paid(bill_id):
    """标记账单为已收"""
    bill = RentBill.query.get_or_404(bill_id)
    bill.status = 'paid'
    bill.updated_at = datetime.now()
    
    # 创建支付记录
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
    
    flash(f'账单已标记为已收', 'success')
    return redirect(url_for('billing.index'))


@bp.route('/<int:bill_id>/partial_paid', methods=['POST'])
def partial_paid(bill_id):
    """部分收款"""
    bill = RentBill.query.get_or_404(bill_id)
    amount = request.form.get('amount', type=float)
    if not amount or amount <= 0:
        flash('请输入有效金额', 'danger')
        return redirect(url_for('billing.detail', bill_id=bill_id))
    
    if amount >= bill.total_amount:
        bill.status = 'paid'
    else:
        bill.status = 'partial'
    bill.updated_at = datetime.now()
    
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
    db.session.commit()
    
    flash(f'已记录部分收款 ¥{amount:.2f}', 'success')
    return redirect(url_for('billing.detail', bill_id=bill_id))