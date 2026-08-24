# agent/tools/db_tools.py
"""
数据库工具函数 - 查询实时数据
"""

from models import db, Room, TenancyRecord, RentBill, PaymentRecord, MeterReading
from datetime import datetime, timedelta
from utils.config_utils import get_cold_water_price, get_hot_water_price


def get_room_bills(room_name, month=None):
    """查询房间账单"""
    if not month:
        month = datetime.now().strftime('%Y-%m')
    
    room = Room.query.filter_by(name=room_name).first()
    if not room:
        return {"error": f"未找到房间 {room_name}"}
    
    year, month_num = map(int, month.split('-'))
    start_date = datetime(year, month_num, 1).date()
    if month_num == 12:
        end_date = datetime(year + 1, 1, 1).date()
    else:
        end_date = datetime(year, month_num + 1, 1).date()
    
    bills = RentBill.query.filter(
        RentBill.room_id == room.id,
        RentBill.period_end >= start_date,
        RentBill.period_end < end_date
    ).all()
    
    if not bills:
        return {
            "room": room_name,
            "month": month,
            "message": f"{room_name} 在 {month} 暂无账单",
            "bills": []
        }
    
    result = []
    total_amount = 0
    total_paid = 0
    for bill in bills:
        payments = PaymentRecord.query.filter_by(bill_id=bill.id).all()
        paid = sum(p.amount for p in payments)
        total_amount += bill.total_amount
        total_paid += paid
        result.append({
            "period": f"{bill.period_start}~{bill.period_end}",
            "rent": bill.rent_amount,
            "electricity": bill.electricity_amount,
            "water": round(bill.cold_water_amount + bill.hot_water_amount, 2),
            "total": bill.total_amount,
            "paid": round(paid, 2),
            "balance": round(bill.total_amount - paid, 2),
            "status": bill.status
        })
    
    return {
        "room": room_name,
        "month": month,
        "bills": result,
        "summary": {
            "total_amount": round(total_amount, 2),
            "total_paid": round(total_paid, 2),
            "total_balance": round(total_amount - total_paid, 2)
        }
    }


def get_room_tenancy(room_name):
    """查询房间租约"""
    room = Room.query.filter_by(name=room_name).first()
    if not room:
        return {"error": f"未找到房间 {room_name}"}
    
    tenancy = TenancyRecord.query.filter_by(room_id=room.id, status='active').first()
    if not tenancy:
        return {"room": room_name, "status": "空置", "message": f"{room_name} 暂无活跃租约"}
    
    return {
        "room": room_name,
        "tenant": tenancy.tenant_name,
        "start_date": tenancy.start_date.strftime('%Y-%m-%d'),
        "end_date": tenancy.end_date.strftime('%Y-%m-%d') if tenancy.end_date else "进行中",
        "monthly_rent": tenancy.monthly_rent,
        "deposit": tenancy.deposit,
        "billing_mode": "按租期" if tenancy.billing_mode == 'term' else "自然月",
        "status": "活跃"
    }


def get_room_usage(room_name, month=None):
    """查询水电用量"""
    if not month:
        month = datetime.now().strftime('%Y-%m')
    
    room = Room.query.filter_by(name=room_name).first()
    if not room:
        return {"error": f"未找到房间 {room_name}"}
    
    year, month_num = map(int, month.split('-'))
    start_date = datetime(year, month_num, 1).date()
    if month_num == 12:
        end_date = datetime(year + 1, 1, 1).date()
    else:
        end_date = datetime(year, month_num + 1, 1).date()
    
    electric = MeterReading.query.filter(
        MeterReading.room_id == room.id,
        MeterReading.resource_type == 'electric',
        MeterReading.reading_date >= start_date,
        MeterReading.reading_date < end_date
    ).order_by(MeterReading.reading_date.asc()).all()
    
    cold = MeterReading.query.filter(
        MeterReading.room_id == room.id,
        MeterReading.resource_type == 'cold_water',
        MeterReading.reading_date >= start_date,
        MeterReading.reading_date < end_date
    ).order_by(MeterReading.reading_date.asc()).all()
    
    hot = MeterReading.query.filter(
        MeterReading.room_id == room.id,
        MeterReading.resource_type == 'hot_water',
        MeterReading.reading_date >= start_date,
        MeterReading.reading_date < end_date
    ).order_by(MeterReading.reading_date.asc()).all()
    
    cold_price = get_cold_water_price()
    hot_price = get_hot_water_price()
    
    electric_usage = round(electric[-1].reading_value - electric[0].reading_value, 2) if len(electric) >= 2 else 0
    cold_usage = round(cold[-1].reading_value - cold[0].reading_value, 2) if len(cold) >= 2 else 0
    hot_usage = round(hot[-1].reading_value - hot[0].reading_value, 2) if len(hot) >= 2 else 0
    
    return {
        "room": room_name,
        "month": month,
        "electric": {
            "usage": electric_usage,
            "unit": "度",
            "price": room.price_per_kwh,
            "cost": round(electric_usage * room.price_per_kwh, 2)
        },
        "cold_water": {
            "usage": cold_usage,
            "unit": "吨",
            "price": cold_price,
            "cost": round(cold_usage * cold_price, 2)
        },
        "hot_water": {
            "usage": hot_usage,
            "unit": "吨",
            "price": hot_price,
            "cost": round(hot_usage * hot_price, 2)
        },
        "total_cost": round(electric_usage * room.price_per_kwh + cold_usage * cold_price + hot_usage * hot_price, 2)
    }


def get_overdue_rooms():
    """查询逾期房间"""
    today = datetime.now().date()
    overdue_bills = RentBill.query.filter(
        RentBill.period_end < today,
        RentBill.status.in_(['pending', 'partial'])
    ).all()
    
    result = {}
    for bill in overdue_bills:
        room_name = bill.room.name if bill.room else f"房间{bill.room_id}"
        payments = PaymentRecord.query.filter_by(bill_id=bill.id).all()
        paid = sum(p.amount for p in payments)
        balance = bill.total_amount - paid
        if room_name not in result:
            result[room_name] = []
        result[room_name].append({
            "period": f"{bill.period_start}~{bill.period_end}",
            "balance": round(balance, 2),
            "days_overdue": (today - bill.period_end).days
        })
    
    return {
        "count": len(result),
        "rooms": result,
        "total_overdue_amount": round(sum(
            sum(item["balance"] for item in items) for items in result.values()
        ), 2)
    }


def get_overview_stats(month=None):
    """获取整体统计"""
    if not month:
        month = datetime.now().strftime('%Y-%m')
    
    year, month_num = map(int, month.split('-'))
    start_date = datetime(year, month_num, 1).date()
    if month_num == 12:
        end_date = datetime(year + 1, 1, 1).date()
    else:
        end_date = datetime(year, month_num + 1, 1).date()
    
    bills = RentBill.query.filter(
        RentBill.period_end >= start_date,
        RentBill.period_end < end_date
    ).all()
    
    total_amount = sum(b.total_amount for b in bills)
    total_paid = 0
    for b in bills:
        payments = PaymentRecord.query.filter_by(bill_id=b.id).all()
        total_paid += sum(p.amount for p in payments)
    
    active_tenancies = TenancyRecord.query.filter_by(status='active').count()
    total_rooms = Room.query.filter_by(status='active').count()
    
    today = datetime.now().date()
    overdue = RentBill.query.filter(
        RentBill.period_end < today,
        RentBill.status.in_(['pending', 'partial'])
    ).count()
    
    return {
        "month": month,
        "total_receivable": round(total_amount, 2),
        "total_paid": round(total_paid, 2),
        "total_balance": round(total_amount - total_paid, 2),
        "bill_count": len(bills),
        "active_tenancies": active_tenancies,
        "total_rooms": total_rooms,
        "occupancy_rate": round(active_tenancies / total_rooms * 100, 1) if total_rooms > 0 else 0,
        "overdue_count": overdue,
        "collection_rate": round(total_paid / total_amount * 100, 1) if total_amount > 0 else 0
    }


def get_public_usage(month=None):
    """查询公共用电"""
    if not month:
        month = datetime.now().strftime('%Y-%m')
    
    year, month_num = map(int, month.split('-'))
    start_date = datetime(year, month_num, 1).date()
    if month_num == 12:
        end_date = datetime(year + 1, 1, 1).date()
    else:
        end_date = datetime(year, month_num + 1, 1).date()
    
    public_rooms = Room.query.filter_by(room_type='公共用电', status='active').all()
    
    result = []
    total_usage = 0
    total_cost = 0
    for room in public_rooms:
        readings = MeterReading.query.filter(
            MeterReading.room_id == room.id,
            MeterReading.resource_type == 'electric',
            MeterReading.reading_date >= start_date,
            MeterReading.reading_date < end_date
        ).order_by(MeterReading.reading_date.asc()).all()
        
        if len(readings) >= 2:
            usage = readings[-1].reading_value - readings[0].reading_value
            cost = usage * room.price_per_kwh
            total_usage += usage
            total_cost += cost
            result.append({
                "room": room.name,
                "usage": round(usage, 2),
                "cost": round(cost, 2)
            })
    
    return {
        "month": month,
        "total_usage": round(total_usage, 2),
        "total_cost": round(total_cost, 2),
        "rooms": result
    }


def get_repair_records(device_type=None):
    """查询维修记录"""
    from models import RepairExpense
    
    query = RepairExpense.query
    if device_type:
        query = query.filter(RepairExpense.repair_item.contains(device_type))
    
    records = query.order_by(RepairExpense.repair_date.desc()).limit(20).all()
    
    result = []
    for r in records:
        result.append({
            "item": r.repair_item,
            "amount": r.amount,
            "date": r.repair_date.strftime('%Y-%m-%d'),
            "cost_owner": "房东" if r.cost_owner == 'landlord' else "租客",
            "person": r.repair_person,
            "note": r.note
        })
    
    return {
        "count": len(result),
        "records": result
    }

# agent/tools/db_tools.py - 新增函数

def get_room_bills_batch(room_names, month=None):
    """
    批量查询多个房间的账单
    :param room_names: 房间名列表，如 ["202", "204", "305", "406"]
    :param month: 月份，格式 YYYY-MM
    """
    if not month:
        month = datetime.now().strftime('%Y-%m')
    
    if isinstance(room_names, str):
        # 如果是字符串，尝试解析为列表
        if ',' in room_names:
            room_names = [r.strip() for r in room_names.split(',')]
        else:
            room_names = [room_names]
    
    results = {}
    errors = []
    
    for name in room_names:
        result = get_room_bills(name, month)
        if 'error' in result:
            errors.append(result)
        else:
            results[name] = result
    
    # 汇总统计
    total_amount = 0
    total_paid = 0
    total_balance = 0
    
    for name, data in results.items():
        if data.get('summary'):
            total_amount += data['summary']['total_amount']
            total_paid += data['summary']['total_paid']
            total_balance += data['summary']['total_balance']
    
    return {
        "type": "batch",
        "month": month,
        "rooms": results,
        "errors": errors,
        "summary": {
            "room_count": len(results),
            "total_amount": round(total_amount, 2),
            "total_paid": round(total_paid, 2),
            "total_balance": round(total_balance, 2)
        }
    }

def get_all_room_rents(exclude_rooms=None):
    """
    获取所有分户出租房间的月租金，可排除指定房间
    :param exclude_rooms: 要排除的房间列表，如 ["201", "203", "301"]
    """
    from models import Room, TenancyRecord
    
    rooms = Room.query.filter_by(status='active', room_type='分户出租').order_by(Room.floor, Room.sort_order).all()
    result = []
    total_rent = 0
    rented_count = 0
    
    exclude_set = set(exclude_rooms or [])
    
    for room in rooms:
        if room.name in exclude_set:
            continue
        tenancy = TenancyRecord.query.filter_by(room_id=room.id, status='active').first()
        if tenancy:
            rent = tenancy.monthly_rent
            total_rent += rent
            rented_count += 1
            result.append({
                "room": room.name,
                "floor": room.floor,
                "tenant": tenancy.tenant_name,
                "monthly_rent": rent,
                "status": "已出租"
            })
        else:
            result.append({
                "room": room.name,
                "floor": room.floor,
                "tenant": None,
                "monthly_rent": None,
                "status": "空置"
            })
    
    return {
        "total_rooms": len(result),
        "rented_count": rented_count,
        "total_monthly_rent": round(total_rent, 2),
        "rooms": result,
        "excluded": exclude_rooms or []
    }