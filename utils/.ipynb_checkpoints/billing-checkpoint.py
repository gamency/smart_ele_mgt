# utils/billing.py
from models import db, Room, TenancyRecord, RentBill, MeterReading, PublicExpense
from datetime import datetime, timedelta
import calendar  # ← 添加这一行
from utils.config_utils import get_cold_water_price, get_hot_water_price


def get_room_usage(room_id, resource_type, start_date, end_date):
    """获取某个房间在指定时间段内的用量"""
    readings = MeterReading.query.filter(
        MeterReading.room_id == room_id,
        MeterReading.resource_type == resource_type,
        MeterReading.reading_date >= start_date,
        MeterReading.reading_date <= end_date,
        MeterReading.reading_value.isnot(None)
    ).order_by(MeterReading.reading_date.asc()).all()

    if len(readings) < 2:
        return 0
    total = readings[-1].reading_value - readings[0].reading_value
    return max(0, total)


def get_room_electricity(room_id, start_date, end_date):
    """获取房间电用量（度）"""
    return get_room_usage(room_id, 'electric', start_date, end_date)


def get_room_cold_water(room_id, start_date, end_date):
    """获取房间冷水用量（吨）"""
    return get_room_usage(room_id, 'cold_water', start_date, end_date)


def get_room_hot_water(room_id, start_date, end_date):
    """获取房间热水用量（吨）"""
    return get_room_usage(room_id, 'hot_water', start_date, end_date)


def get_public_share(room_id, start_date, end_date):
    """获取公共分摊金额（按活跃租户数平摊）"""
    # 获取该时间段内活跃租户数
    active_tenants = TenancyRecord.query.filter(
        TenancyRecord.status == 'active',
        TenancyRecord.start_date <= end_date,
        db.or_(
            TenancyRecord.end_date.is_(None),
            TenancyRecord.end_date >= start_date
        )
    ).count()

    if active_tenants == 0:
        return 0

    # 检查 is_shareable 字段是否存在（兼容处理）
    from sqlalchemy import inspect
    inspector = inspect(db.engine)
    has_is_shareable = 'is_shareable' in [c['name'] for c in inspector.get_columns('public_expenses')]

    if has_is_shareable:
        shareable_expenses = PublicExpense.query.filter(
            PublicExpense.expense_date >= start_date,
            PublicExpense.expense_date <= end_date,
            PublicExpense.is_shareable == True
        ).all()
    else:
        # 字段不存在，所有公共支出参与分摊
        shareable_expenses = PublicExpense.query.filter(
            PublicExpense.expense_date >= start_date,
            PublicExpense.expense_date <= end_date
        ).all()

    total_expense = sum(e.amount for e in shareable_expenses)
    return round(total_expense / active_tenants, 2)


def calculate_rent_prorated(tenancy, start_date, end_date):
    """按天折算租金"""
    effective_start = max(tenancy.start_date, start_date)
    effective_end = min(tenancy.end_date or end_date, end_date)

    if effective_start >= effective_end:
        return 0

    total_days = (end_date - start_date).days + 1
    days_lived = (effective_end - effective_start).days + 1

    return round(tenancy.monthly_rent * days_lived / total_days, 2)


def generate_bill_for_tenancy(tenancy, year=None, month=None, force_update=False):
    """
    为单个租约生成账单
    如果 tenancy.billing_mode == 'term'，则根据租约起始日计算周期
    否则使用传入的 year, month 作为自然月
    """
    # 确定账单周期
    if tenancy.billing_mode == 'term':
        # 按租期模式：使用当前日期作为参考，找到最近的周期
        ref_date = datetime.now().date()
        period_start, period_end = get_term_period(tenancy, ref_date)
        if period_start is None:
            return None
        # 检查该周期是否已有账单
        bill_key = f"{period_start.strftime('%Y-%m-%d')}~{period_end.strftime('%Y-%m-%d')}"
        existing = RentBill.query.filter_by(
            room_id=tenancy.room_id,
            tenancy_id=tenancy.id,
            bill_month=bill_key
        ).first()
        # 如果账单已存在且不需要更新，返回
        if existing and not force_update:
            return existing
    else:
        # 自然月模式
        if not year or not month:
            today = datetime.now().date()
            year = today.year
            month = today.month
        start_date = datetime(year, month, 1).date()
        if month == 12:
            end_date = datetime(year + 1, 1, 1).date() - timedelta(days=1)
        else:
            end_date = datetime(year, month + 1, 1).date() - timedelta(days=1)
        period_start = start_date
        period_end = end_date
        bill_key = f"{year}-{month:02d}"
        existing = RentBill.query.filter_by(
            room_id=tenancy.room_id,
            tenancy_id=tenancy.id,
            bill_month=bill_key
        ).first()
        if existing and not force_update:
            return existing
    
    # 检查租约是否覆盖该周期
    if tenancy.end_date and tenancy.end_date < period_start:
        return None
    if tenancy.start_date > period_end:
        return None
    
    room = tenancy.room
    
    # 计算各项费用（使用 period_start, period_end）
    rent_amount = calculate_rent_prorated(tenancy, period_start, period_end)
    electricity_usage = get_room_electricity(room.id, period_start, period_end)
    cold_water_usage = get_room_cold_water(room.id, period_start, period_end)
    hot_water_usage = get_room_hot_water(room.id, period_start, period_end)
    
    electricity_price = room.price_per_kwh if room.price_per_kwh else 1.0
    cold_water_price = get_cold_water_price()
    hot_water_price = get_hot_water_price()
    
    electricity_amount_cost = round(electricity_usage * electricity_price, 2)
    cold_water_amount_cost = round(cold_water_usage * cold_water_price, 2)
    hot_water_amount_cost = round(hot_water_usage * hot_water_price, 2)
    public_share_amount = get_public_share(room.id, period_start, period_end)
    
    total_amount = round(rent_amount + electricity_amount_cost + cold_water_amount_cost +
                         hot_water_amount_cost + public_share_amount, 2)
    
    if existing:
        # 更新已有账单
        existing.rent_amount = rent_amount
        existing.electricity_amount = electricity_amount_cost
        existing.cold_water_amount = cold_water_amount_cost
        existing.hot_water_amount = hot_water_amount_cost
        existing.public_share_amount = public_share_amount
        existing.total_amount = total_amount
        existing.period_start = period_start
        existing.period_end = period_end
        existing.updated_at = datetime.now()
        db.session.commit()
        return existing
    else:
        # 创建新账单
        bill = RentBill(
            room_id=tenancy.room_id,
            tenancy_id=tenancy.id,
            bill_month=bill_key,
            period_start=period_start,
            period_end=period_end,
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


def generate_bills_for_month(year=None, month=None, force_update=True):
    """
    为所有活跃租约生成账单
    对于自然月模式，生成指定月份的账单
    对于按租期模式，生成当前周期账单
    """
    # 获取所有活跃租约
    tenancies = TenancyRecord.query.filter_by(status='active').all()
    
    new_count = 0
    updated_count = 0
    for tenancy in tenancies:
        if tenancy.billing_mode == 'term':
            # 按租期：不传 year, month
            bill = generate_bill_for_tenancy(tenancy, force_update=force_update)
        else:
            if not year or not month:
                today = datetime.now().date()
                year = today.year
                month = today.month
            bill = generate_bill_for_tenancy(tenancy, year, month, force_update=force_update)
        
        if bill:
            if bill.id and bill.updated_at:
                updated_count += 1
            else:
                new_count += 1
    db.session.commit()
    return new_count, updated_count

def add_months(date, months):
    """将日期增加指定月数"""
    year = date.year + (date.month + months - 1) // 12
    month = (date.month + months - 1) % 12 + 1
    day = date.day
    # 处理月末情况（例如2月30日）
    max_day = calendar.monthrange(year, month)[1]
    if day > max_day:
        day = max_day
    return datetime(year, month, day).date()

def get_term_period(tenancy, reference_date=None):
    """
    计算按租期模式下，reference_date 所在的账单周期
    返回 (period_start, period_end)
    """
    if reference_date is None:
        reference_date = datetime.now().date()
    
    # 租约开始日期
    start = tenancy.start_date
    if reference_date < start:
        return None, None
    
    # 计算从 start 到 reference_date 经过了多少个完整的周期
    # 周期长度为自然月（每月同一天）
    months = (reference_date.year - start.year) * 12 + (reference_date.month - start.month)
    # 如果 reference_date 的日小于 start 的日，说明还没到该月周期日，需要减1
    if reference_date.day < start.day:
        months -= 1
    
    period_start = add_months(start, months)
    period_end = add_months(start, months + 1) - timedelta(days=1)
    return period_start, period_end