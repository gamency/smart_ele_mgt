# utils/billing.py
from models import db, Room, TenancyRecord, RentBill, MeterReading, PublicExpense
from datetime import datetime, timedelta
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


def generate_bill_for_tenancy(tenancy, year, month, force_update=False):
    """
    为单个租约生成或更新指定自然月的账单

    Args:
        tenancy: 租约对象
        year: 年份
        month: 月份
        force_update: 如果账单已存在，是否强制更新（默认False，设为True则重新计算）
    """
    # 检查是否已存在该月账单
    existing = RentBill.query.filter_by(
        room_id=tenancy.room_id,
        tenancy_id=tenancy.id,
        bill_month=f"{year}-{month:02d}"
    ).first()

    start_date = datetime(year, month, 1).date()
    if month == 12:
        end_date = datetime(year + 1, 1, 1).date() - timedelta(days=1)
    else:
        end_date = datetime(year, month + 1, 1).date() - timedelta(days=1)

    # 检查租约是否覆盖该月份
    if tenancy.end_date and tenancy.end_date < start_date:
        return None
    if tenancy.start_date > end_date:
        return None

    room = tenancy.room

    # ===== 计算各项费用 =====
    rent_amount = calculate_rent_prorated(tenancy, start_date, end_date)

    electricity_usage = get_room_electricity(room.id, start_date, end_date)
    cold_water_usage = get_room_cold_water(room.id, start_date, end_date)
    hot_water_usage = get_room_hot_water(room.id, start_date, end_date)

    electricity_price = room.price_per_kwh if room.price_per_kwh else 1.0
    cold_water_price = get_cold_water_price()
    hot_water_price = get_hot_water_price()

    electricity_amount_cost = round(electricity_usage * electricity_price, 2)
    cold_water_amount_cost = round(cold_water_usage * cold_water_price, 2)
    hot_water_amount_cost = round(hot_water_usage * hot_water_price, 2)
    public_share_amount = get_public_share(room.id, start_date, end_date)

    total_amount = round(rent_amount + electricity_amount_cost + cold_water_amount_cost +
                         hot_water_amount_cost + public_share_amount, 2)

    if existing:
        # ===== 关键修复：账单已存在，更新而不是跳过 =====
        if force_update or existing.electricity_amount == 0:
            # 只有强制更新或电费为0时才更新
            existing.rent_amount = rent_amount
            existing.electricity_amount = electricity_amount_cost
            existing.cold_water_amount = cold_water_amount_cost
            existing.hot_water_amount = hot_water_amount_cost
            existing.public_share_amount = public_share_amount
            existing.total_amount = total_amount
            existing.updated_at = datetime.now()
            db.session.commit()
        return existing
    else:
        # 创建新账单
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


def generate_bills_for_month(year, month, force_update=True):
    """
    为所有活跃租约生成或更新指定月份的账单

    Args:
        year: 年份
        month: 月份
        force_update: 是否强制更新已存在的账单（默认True）
    """
    start_date = datetime(year, month, 1).date()
    if month == 12:
        end_date = datetime(year + 1, 1, 1).date() - timedelta(days=1)
    else:
        end_date = datetime(year, month + 1, 1).date() - timedelta(days=1)

    tenancies = TenancyRecord.query.filter(
        TenancyRecord.status == 'active',
        TenancyRecord.start_date <= end_date,
        db.or_(
            TenancyRecord.end_date.is_(None),
            TenancyRecord.end_date >= start_date
        )
    ).all()

    count = 0
    updated_count = 0
    for tenancy in tenancies:
        bill = generate_bill_for_tenancy(tenancy, year, month, force_update=force_update)
        if bill:
            if bill.id and bill.updated_at:  # 已存在并更新
                updated_count += 1
            elif bill.id:  # 新创建
                count += 1
    db.session.commit()
    return count, updated_count