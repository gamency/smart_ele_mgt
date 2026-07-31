# utils/billing.py
from models import db, Room, TenancyRecord, RentBill, MeterReading, PublicExpense
from datetime import datetime, timedelta
import calendar
from utils.config_utils import get_effective_water_prices


def add_months(date, months):
    year = date.year + (date.month + months - 1) // 12
    month = (date.month + months - 1) % 12 + 1
    day = date.day
    max_day = calendar.monthrange(year, month)[1]
    if day > max_day:
        day = max_day
    return datetime(year, month, day).date()


def get_term_period(tenancy, ref_date=None):
    if ref_date is None:
        ref_date = datetime.now().date()
    start = tenancy.start_date
    if ref_date < start:
        return None, None, None
    months = (ref_date.year - start.year) * 12 + (ref_date.month - start.month)
    if ref_date.day < start.day:
        months -= 1
    period_start = add_months(start, months)
    period_end = add_months(start, months + 1)
    period_label = f"{period_start.strftime('%Y-%m-%d')}~{period_end.strftime('%Y-%m-%d')}"
    return period_start, period_end, period_label


def get_room_usage(room_id, resource_type, start_date, end_date):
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
    return get_room_usage(room_id, 'electric', start_date, end_date)


def get_room_cold_water(room_id, start_date, end_date):
    return get_room_usage(room_id, 'cold_water', start_date, end_date)


def get_room_hot_water(room_id, start_date, end_date):
    return get_room_usage(room_id, 'hot_water', start_date, end_date)


def get_public_share(room_id, start_date, end_date):
    import time
    from sqlalchemy import inspect
    from sqlalchemy.exc import OperationalError
    
    max_retries = 3
    for attempt in range(max_retries):
        try:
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
            
            inspector = inspect(db.engine)
            has_is_shareable = 'is_shareable' in [c['name'] for c in inspector.get_columns('public_expenses')]
            
            if has_is_shareable:
                shareable_expenses = PublicExpense.query.filter(
                    PublicExpense.expense_date >= start_date,
                    PublicExpense.expense_date <= end_date,
                    PublicExpense.is_shareable == True
                ).all()
            else:
                shareable_expenses = PublicExpense.query.filter(
                    PublicExpense.expense_date >= start_date,
                    PublicExpense.expense_date <= end_date
                ).all()
            
            total_expense = sum(e.amount for e in shareable_expenses)
            return round(total_expense / active_tenants, 2) if active_tenants > 0 else 0
            
        except OperationalError as e:
            if 'database is locked' in str(e) and attempt < max_retries - 1:
                time.sleep(0.2 * (attempt + 1))  # 递增等待时间
                continue
            else:
                raise
        except Exception as e:
            raise


def calculate_rent_prorated(tenancy, start_date, end_date):
    effective_start = max(tenancy.start_date, start_date)
    effective_end = min(tenancy.end_date or end_date, end_date)
    if effective_start >= effective_end:
        return 0
    total_days = (end_date - start_date).days + 1
    days_lived = (effective_end - effective_start).days + 1
    return round(tenancy.monthly_rent * days_lived / total_days, 2)


def is_natural_month_bill(bill_month):
    if not bill_month:
        return False
    parts = bill_month.split('-')
    if len(parts) != 2:
        return False
    try:
        year = int(parts[0])
        month = int(parts[1])
        return 1 <= month <= 12 and 2000 <= year <= 2100
    except ValueError:
        return False


def cleanup_old_bills(tenancy):
    if tenancy.billing_mode != 'term':
        return 0
    all_bills = RentBill.query.filter_by(tenancy_id=tenancy.id).all()
    old_bills = [b for b in all_bills if is_natural_month_bill(b.bill_month)]
    for bill in old_bills:
        db.session.delete(bill)
    db.session.commit()
    return len(old_bills)


def get_fixed_day_period(tenancy, ref_date=None):
    """
    按固定交租日计算账单周期（包含结束日当天）
    例：6.7 ~ 7.7，7.7 ~ 8.7
    """
    if ref_date is None:
        ref_date = datetime.now().date()
    
    start = tenancy.start_date
    collection_day = tenancy.collection_day or start.day
    
    if ref_date < start:
        return None, None, None
    
    current = start
    while current <= ref_date:
        if current.month == 12:
            next_date = datetime(current.year + 1, 1, collection_day).date()
        else:
            next_date = datetime(current.year, current.month + 1, collection_day).date()
        
        if ref_date < next_date:
            period_start = current
            period_end = next_date  # ✅ 包含结束日当天
            period_label = f"{period_start.strftime('%Y-%m-%d')}~{period_end.strftime('%Y-%m-%d')}"
            return period_start, period_end, period_label
        
        current = next_date
    
    return None, None, None


def get_next_collection_date(tenancy, ref_date=None):
    if ref_date is None:
        ref_date = datetime.now().date()
    start = tenancy.start_date
    collection_day = tenancy.collection_day or start.day

    # 如果 ref_date 正好是交租日，则直接返回下个月的交租日
    if ref_date.day == collection_day:
        # 推进到下个月
        if ref_date.month == 12:
            return datetime(ref_date.year + 1, 1, collection_day).date()
        else:
            return datetime(ref_date.year, ref_date.month + 1, collection_day).date()

    # 否则，如果 ref_date 在交租日之前，返回本月的交租日
    if ref_date.day < collection_day:
        return datetime(ref_date.year, ref_date.month, collection_day).date()
    
    # 如果 ref_date 在交租日之后，返回下个月的交租日
    if ref_date.month == 12:
        return datetime(ref_date.year + 1, 1, collection_day).date()
    else:
        return datetime(ref_date.year, ref_date.month + 1, collection_day).date()


def generate_bill_for_tenancy(tenancy, year=None, month=None, ref_date=None, force_update=True):
    """
    为单个租约生成或更新账单
    
    自然月模式：year, month 指定月份
    按租期模式：ref_date 指定参考日期，生成该日期所在的周期
    
    核心逻辑：
    1. 首月（period_start == tenancy.start_date）：只收租金，不收水电
    2. 后续周期：预收下月房租 + 上期水电费
    3. 去重基于 (room_id, period_start, period_end) 精确匹配
    4. 水费价格支持房间独立模式（统一冷水价 / 冷热水分开）
    """
    from utils.config_utils import get_effective_water_prices
    
    if tenancy.billing_mode == 'term':
        if ref_date is None:
            ref_date = datetime.now().date()
        
        period_start, period_end, period_label = get_fixed_day_period(tenancy, ref_date)
        if period_start is None:
            return None
        
        is_first_month = (period_start == tenancy.start_date)
        
        existing = RentBill.query.filter_by(
            room_id=tenancy.room_id,
            period_start=period_start,
            period_end=period_end
        ).first()
        
        if existing and existing.status == 'paid' and not force_update:
            return existing
        
        rent_amount = tenancy.monthly_rent
        
        if is_first_month:
            electricity_amount = 0
            cold_water_amount = 0
            hot_water_amount = 0
            public_share_amount = 0
            rent_note = f"首月租金 ({period_start.strftime('%m/%d')}~{period_end.strftime('%m/%d')})"
            total_amount = rent_amount
        else:
            collection_day = tenancy.collection_day or tenancy.start_date.day
            
            if period_start.month == 1:
                water_start = datetime(period_start.year - 1, 12, collection_day).date()
            else:
                water_start = datetime(period_start.year, period_start.month - 1, collection_day).date()
            # water_end = period_start - timedelta(days=1)
            water_end = period_start
            
            electricity_usage = get_room_electricity(tenancy.room.id, water_start, water_end)
            cold_water_usage = get_room_cold_water(tenancy.room.id, water_start, water_end)
            hot_water_usage = get_room_hot_water(tenancy.room.id, water_start, water_end)
            
            electricity_price = tenancy.room.price_per_kwh or 1.0
            
            # ===== 使用房间有效水价 =====
            cold_price, hot_price, water_mode = get_effective_water_prices(tenancy.room)
            
            electricity_amount = round(electricity_usage * electricity_price, 2)
            cold_water_amount = round(cold_water_usage * cold_price, 2)
            hot_water_amount = round(hot_water_usage * hot_price, 2)
            public_share_amount = get_public_share(tenancy.room.id, water_start, water_end)
            
            next_collection = get_next_collection_date(tenancy, period_start)
            rent_note = f"预收 {period_start.strftime('%m/%d')}~{next_collection.strftime('%m/%d')}"
            
            if water_mode == 'unified' and hot_water_usage > 0:
                rent_note = f"{rent_note} (统一冷水价)"
            
            total_amount = round(rent_amount + electricity_amount + cold_water_amount + 
                                hot_water_amount + public_share_amount, 2)
        
        if existing:
            existing.rent_amount = rent_amount
            existing.electricity_amount = electricity_amount
            existing.cold_water_amount = cold_water_amount
            existing.hot_water_amount = hot_water_amount
            existing.public_share_amount = public_share_amount
            existing.total_amount = total_amount
            existing.period_start = period_start
            existing.period_end = period_end
            existing.rent_note = rent_note
            existing.updated_at = datetime.now()
            db.session.commit()
            return existing
        else:
            bill = RentBill(
                room_id=tenancy.room_id,
                tenancy_id=tenancy.id,
                bill_month=period_label,
                period_start=period_start,
                period_end=period_end,
                rent_amount=rent_amount,
                electricity_amount=electricity_amount,
                cold_water_amount=cold_water_amount,
                hot_water_amount=hot_water_amount,
                public_share_amount=public_share_amount,
                other_amount=0,
                total_amount=total_amount,
                status='pending',
                rent_note=rent_note
            )
            db.session.add(bill)
            db.session.commit()
            return bill
    
    else:
        # ===== 自然月模式 =====
        if not year or not month:
            today = datetime.now().date()
            year = today.year
            month = today.month
        
        start_date = datetime(year, month, 1).date()
        if month == 12:
            end_date = datetime(year + 1, 1, 1).date() - timedelta(days=1)
        else:
            end_date = datetime(year, month + 1, 1).date() - timedelta(days=1)
        
        bill_month = f"{year}-{month:02d}"
        
        existing = RentBill.query.filter_by(
            room_id=tenancy.room_id,
            period_start=start_date,
            period_end=end_date
        ).first()
        
        if existing and existing.status == 'paid' and not force_update:
            return existing
        
        if tenancy.end_date and tenancy.end_date < start_date:
            return None
        if tenancy.start_date > end_date:
            return None
        
        room = tenancy.room
        
        rent_amount = calculate_rent_prorated(tenancy, start_date, end_date)
        electricity_usage = get_room_electricity(room.id, start_date, end_date)
        cold_water_usage = get_room_cold_water(room.id, start_date, end_date)
        hot_water_usage = get_room_hot_water(room.id, start_date, end_date)
        
        electricity_price = room.price_per_kwh or 1.0
        
        # ===== 使用房间有效水价 =====
        cold_price, hot_price, water_mode = get_effective_water_prices(room)
        
        electricity_amount = round(electricity_usage * electricity_price, 2)
        cold_water_amount = round(cold_water_usage * cold_price, 2)
        hot_water_amount = round(hot_water_usage * hot_price, 2)
        public_share_amount = get_public_share(room.id, start_date, end_date)
        
        total_amount = round(rent_amount + electricity_amount + cold_water_amount + 
                            hot_water_amount + public_share_amount, 2)
        
        if existing:
            existing.rent_amount = rent_amount
            existing.electricity_amount = electricity_amount
            existing.cold_water_amount = cold_water_amount
            existing.hot_water_amount = hot_water_amount
            existing.public_share_amount = public_share_amount
            existing.total_amount = total_amount
            existing.period_start = start_date
            existing.period_end = end_date
            existing.rent_note = "自然月租金"
            existing.updated_at = datetime.now()
            db.session.commit()
            return existing
        else:
            bill = RentBill(
                room_id=tenancy.room_id,
                tenancy_id=tenancy.id,
                bill_month=bill_month,
                period_start=start_date,
                period_end=end_date,
                rent_amount=rent_amount,
                electricity_amount=electricity_amount,
                cold_water_amount=cold_water_amount,
                hot_water_amount=hot_water_amount,
                public_share_amount=public_share_amount,
                other_amount=0,
                total_amount=total_amount,
                status='pending',
                rent_note="自然月租金"
            )
            db.session.add(bill)
            db.session.commit()
            return bill

def generate_all_term_bills(tenancy, force_update=True, cleanup=True):
    if tenancy.billing_mode != 'term':
        return 0, 0

    new_count = 0
    updated_count = 0

    if cleanup:
        deleted = cleanup_old_bills(tenancy)
        if deleted > 0:
            print(f"清理了 {deleted} 条旧账单 (租约ID: {tenancy.id})")

    current_ref = tenancy.start_date
    today = datetime.now().date()
    processed = set()
    max_cycles = 60
    cycles = 0

    while current_ref <= today and cycles < max_cycles:
        cycles += 1
        period_start, period_end, period_label = get_term_period(tenancy, current_ref)
        if period_start is None:
            break

        if period_label in processed:
            current_ref = add_months(current_ref, 1)
            continue
        processed.add(period_label)

        bill = generate_bill_for_tenancy(
            tenancy,
            ref_date=current_ref,
            force_update=force_update
        )
        if bill:
            if bill.id and bill.updated_at:
                updated_count += 1
            else:
                new_count += 1

        current_ref = add_months(current_ref, 1)

    db.session.commit()
    return new_count, updated_count


def generate_bills_for_month(year=None, month=None, force_update=False):
    """
    为所有活跃租约生成账单
    自然月模式：生成指定月份的账单
    按租期模式：补全所有历史周期账单（从租约开始到当前）
    """
    tenancies = TenancyRecord.query.filter_by(status='active').all()
    
    new_count = 0
    updated_count = 0
    
    for tenancy in tenancies:
        if tenancy.billing_mode == 'term':
            # 按租期模式：从租约开始到当前，逐月生成所有周期账单
            current_ref = tenancy.start_date
            today = datetime.now().date()
            processed = set()
            max_cycles = 60
            cycles = 0
            
            while current_ref <= today and cycles < max_cycles:
                cycles += 1
                period_start, period_end, period_label = get_fixed_day_period(tenancy, current_ref)
                if period_start is None:
                    break
                
                if period_label in processed:
                    current_ref = get_next_collection_date(tenancy, current_ref)
                    continue
                processed.add(period_label)
                
                # 检查账单是否已存在
                existing = RentBill.query.filter_by(
                    room_id=tenancy.room_id,
                    period_start=period_start,
                    period_end=period_end
                ).first()
                
                if existing:
                    if force_update:
                        # 强制更新
                        bill = generate_bill_for_tenancy(
                            tenancy,
                            ref_date=current_ref,
                            force_update=True
                        )
                        if bill:
                            updated_count += 1
                else:
                    # 不存在则创建
                    bill = generate_bill_for_tenancy(
                        tenancy,
                        ref_date=current_ref,
                        force_update=False
                    )
                    if bill:
                        new_count += 1
                
                current_ref = get_next_collection_date(tenancy, current_ref)
        else:
            # 自然月模式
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


def generate_initial_bill(tenancy, start_date):
    """生成首月账单（仅含租金，不含水电）"""
    room = tenancy.room
    
    collection_day = tenancy.collection_day or start_date.day
    if start_date.month == 12:
        next_collection = datetime(start_date.year + 1, 1, collection_day).date()
    else:
        next_collection = datetime(start_date.year, start_date.month + 1, collection_day).date()
    
    period_end = next_collection - timedelta(days=1)
    period_start = start_date
    
    # 首月租金：整月租金（满交）
    rent_amount = tenancy.monthly_rent
    
    existing = RentBill.query.filter_by(
        room_id=room.id,
        tenancy_id=tenancy.id,
        period_start=period_start,
        period_end=period_end
    ).first()
    
    if existing:
        existing.rent_amount = rent_amount
        existing.electricity_amount = 0
        existing.cold_water_amount = 0
        existing.hot_water_amount = 0
        existing.public_share_amount = 0
        existing.total_amount = rent_amount
        existing.rent_note = f'首月租金 ({period_start.strftime("%m/%d")}~{period_end.strftime("%m/%d")})'
        existing.updated_at = datetime.now()
        db.session.commit()
        return existing
    
    bill = RentBill(
        room_id=room.id,
        tenancy_id=tenancy.id,
        bill_month=start_date.strftime('%Y-%m'),
        period_start=period_start,
        period_end=period_end,
        rent_amount=rent_amount,
        electricity_amount=0,
        cold_water_amount=0,
        hot_water_amount=0,
        public_share_amount=0,
        other_amount=0,
        total_amount=rent_amount,
        status='pending',
        rent_note=f'首月租金 ({period_start.strftime("%m/%d")}~{period_end.strftime("%m/%d")})'
    )
    db.session.add(bill)
    db.session.commit()
    return bill