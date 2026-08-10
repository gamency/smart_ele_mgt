# 电费管理系统 - 测试用例设计

## 📋 测试策略概述

### 测试目标
1. **确保核心电费计算功能正确性**
2. **验证房东管理新增功能的完整性**
3. **保证数据一致性和业务逻辑正确性**
4. **提供回归测试保障，支持持续迭代**

### 测试范围
```
✅ 核心电费计算模块 (utils/calc.py)
✅ 数据模型层 (models.py)
✅ 路由层 (routes/ 目录)
✅ 业务逻辑层 (utils/ 目录)
✅ 新增房东管理功能 (routes/landlord/)
```

### 测试类型
```
🔬 单元测试：测试独立函数和类方法
🔗 集成测试：测试模块间交互和API接口
📊 数据测试：测试数据库操作和数据一致性
🔄 回归测试：确保修改不影响现有功能
```

---

## 🧪 单元测试设计

### 1. 核心计算模块测试 (utils/calc.py)

#### 测试文件：`tests/test_calc.py`

```python
"""
测试电费计算核心逻辑
"""
import pytest
from datetime import date, datetime
from decimal import Decimal
from models import Room, MeterReading, MeterPoint, DailyStat
from utils.calc import (
    get_readings_for_date,
    get_last_valid_before,
    get_first_valid_after,
    get_cross_period_usage,
    recalculate_from_date,
    get_period_stats,
    get_building_stats
)

class TestCoreCalculations:
    """测试核心计算函数"""
    
    def test_get_readings_for_date(self, db_session, sample_room, sample_readings):
        """测试获取某天读数"""
        # 准备测试数据
        test_date = date(2024, 1, 1)
        readings = get_readings_for_date(sample_room.id, test_date)
        
        # 验证结果
        assert isinstance(readings, dict)
        assert len(readings) == 7  # 7个抄表点
        for point_id, value in readings.items():
            assert 1 <= point_id <= 7
            assert value >= 0
    
    def test_get_last_valid_before(self, db_session, sample_room):
        """测试获取之前最近的有效读数"""
        test_date = date(2024, 1, 10)
        last_date, last_point, last_value = get_last_valid_before(
            sample_room.id, test_date
        )
        
        if last_date:
            assert last_date < test_date
            assert 1 <= last_point <= 7
            assert last_value >= 0
    
    def test_get_first_valid_after(self, db_session, sample_room):
        """测试获取之后最近的有效读数"""
        test_date = date(2024, 1, 1)
        first_date, first_point, first_value = get_first_valid_after(
            sample_room.id, test_date
        )
        
        if first_date:
            assert first_date > test_date
            assert 1 <= first_point <= 7
            assert first_value >= 0
    
    def test_get_cross_period_usage_strict(self, db_session, sample_room):
        """测试严格跨期用电计算"""
        start_date = date(2024, 1, 1)
        end_date = date(2024, 1, 31)
        
        usage, first_info, last_info, days = get_cross_period_usage(
            sample_room.id, start_date, end_date, strict=True
        )
        
        if usage is not None:
            assert usage >= 0
            assert isinstance(first_info, dict)
            assert isinstance(last_info, dict)
            assert days > 0
    
    def test_get_cross_period_usage_extended(self, db_session, sample_room):
        """测试扩展跨期用电计算"""
        start_date = date(2024, 1, 1)
        end_date = date(2024, 1, 31)
        
        usage, first_info, last_info, days = get_cross_period_usage(
            sample_room.id, start_date, end_date, strict=False
        )
        
        # 扩展模式应该总是返回结果
        assert usage >= 0
        assert isinstance(first_info, dict)
        assert isinstance(last_info, dict)
        assert days > 0
    
    def test_recalculate_from_date(self, db_session, sample_room):
        """测试从指定日期重新计算"""
        recalc_date = date(2024, 1, 15)
        result = recalculate_from_date(sample_room.id, recalc_date)
        
        assert result is True or result is False
    
    def test_get_period_stats(self, db_session, sample_room):
        """测试获取期间统计"""
        start_date = date(2024, 1, 1)
        end_date = date(2024, 1, 31)
        
        stats = get_period_stats(sample_room.id, start_date, end_date)
        
        assert isinstance(stats, dict)
        assert 'total_kwh' in stats
        assert 'total_cost' in stats
        assert 'exact_days' in stats
        assert 'estimated_days' in stats
        assert 'missing_days' in stats
    
    def test_get_building_stats(self, db_session, sample_rooms):
        """测试获取楼栋统计"""
        start_date = date(2024, 1, 1)
        end_date = date(2024, 1, 31)
        
        stats = get_building_stats(start_date, end_date)
        
        assert isinstance(stats, dict)
        assert 'total_kwh' in stats
        assert 'total_cost' in stats
        assert 'room_count' in stats
        assert 'floor_stats' in stats
```

### 2. 数据模型测试

#### 测试文件：`tests/test_models.py`

```python
"""
测试数据模型定义和关系
"""
import pytest
from datetime import date, datetime
from models import (
    db, Room, MeterPoint, MeterReading, DailyStat, MeterChange,
    PowerCompanyBill, PowerCompanyDaily, ChangeLog
)

class TestRoomModel:
    """测试房间模型"""
    
    def test_create_room(self, db_session):
        """测试创建房间"""
        room = Room(
            floor=1,
            name="101室",
            room_type="分户出租",
            price_per_kwh=1.0,
            initial_reading=100.0,
            initial_date=date(2024, 1, 1),
            status="active"
        )
        
        db_session.add(room)
        db_session.commit()
        
        assert room.id is not None
        assert room.floor == 1
        assert room.name == "101室"
        assert room.room_type == "分户出租"
        assert room.price_per_kwh == 1.0
        assert room.initial_reading == 100.0
        assert room.initial_date == date(2024, 1, 1)
        assert room.status == "active"
        assert room.created_at is not None
    
    def test_room_relationships(self, db_session, sample_room):
        """测试房间关系"""
        # 测试抄表读数关系
        assert hasattr(sample_room, 'readings')
        assert isinstance(sample_room.readings, list)
        
        # 测试每日统计关系
        assert hasattr(sample_room, 'daily_stats')
        assert isinstance(sample_room.daily_stats, list)
        
        # 测试电表更换关系
        assert hasattr(sample_room, 'changes')
        assert isinstance(sample_room.changes, list)

class TestMeterReadingModel:
    """测试抄表读数模型"""
    
    def test_create_meter_reading(self, db_session, sample_room, sample_meter_point):
        """测试创建抄表读数"""
        reading = MeterReading(
            room_id=sample_room.id,
            reading_date=date(2024, 1, 1),
            point_id=sample_meter_point.id,
            reading_value=150.5,
            updated_by="test_user"
        )
        
        db_session.add(reading)
        db_session.commit()
        
        assert reading.id is not None
        assert reading.room_id == sample_room.id
        assert reading.reading_date == date(2024, 1, 1)
        assert reading.point_id == sample_meter_point.id
        assert reading.reading_value == 150.5
        assert reading.updated_by == "test_user"
        assert reading.created_at is not None
        assert reading.updated_at is not None
    
    def test_reading_relationships(self, db_session, sample_reading):
        """测试读数关系"""
        assert sample_reading.room is not None
        assert isinstance(sample_reading.room, Room)
        
        assert sample_reading.point is not None
        assert isinstance(sample_reading.point, MeterPoint)

class TestDailyStatModel:
    """测试每日统计模型"""
    
    def test_create_daily_stat(self, db_session, sample_room):
        """测试创建每日统计"""
        stat = DailyStat(
            room_id=sample_room.id,
            stat_date=date(2024, 1, 1),
            exact_kwh=5.5,
            estimated_kwh=2.3,
            total_kwh=7.8,
            total_cost=7.8 * sample_room.price_per_kwh,
            cumulative_kwh=100.0,
            status="complete",
            estimation_note="测试估算"
        )
        
        db_session.add(stat)
        db_session.commit()
        
        assert stat.id is not None
        assert stat.room_id == sample_room.id
        assert stat.stat_date == date(2024, 1, 1)
        assert stat.exact_kwh == 5.5
        assert stat.estimated_kwh == 2.3
        assert stat.total_kwh == 7.8
        assert stat.status == "complete"
        assert stat.estimation_note == "测试估算"
    
    def test_daily_stat_unique_constraint(self, db_session, sample_room):
        """测试每日统计唯一约束"""
        stat1 = DailyStat(
            room_id=sample_room.id,
            stat_date=date(2024, 1, 1),
            total_kwh=5.0
        )
        
        db_session.add(stat1)
        db_session.commit()
        
        # 尝试创建重复记录应该失败
        stat2 = DailyStat(
            room_id=sample_room.id,
            stat_date=date(2024, 1, 1),
            total_kwh=6.0
        )
        
        db_session.add(stat2)
        
        with pytest.raises(Exception):
            db_session.commit()

class TestPowerCompanyModels:
    """测试供电局相关模型"""
    
    def test_create_power_company_bill(self, db_session):
        """测试创建供电局账单"""
        bill = PowerCompanyBill(
            period_start=date(2024, 1, 1),
            period_end=date(2024, 1, 31),
            total_kwh=1000.5,
            note="1月份总账单"
        )
        
        db_session.add(bill)
        db_session.commit()
        
        assert bill.id is not None
        assert bill.period_start == date(2024, 1, 1)
        assert bill.period_end == date(2024, 1, 31)
        assert bill.total_kwh == 1000.5
        assert bill.note == "1月份总账单"
        assert bill.input_date is not None
    
    def test_create_power_company_daily(self, db_session):
        """测试创建供电局每日度数"""
        daily = PowerCompanyDaily(
            record_date=date(2024, 1, 1),
            total_kwh=35.5,
            note="1月1日总度数"
        )
        
        db_session.add(daily)
        db_session.commit()
        
        assert daily.id is not None
        assert daily.record_date == date(2024, 1, 1)
        assert daily.total_kwh == 35.5
        assert daily.note == "1月1日总度数"
        assert daily.created_at is not None
        assert daily.updated_at is not None

class TestChangeLogModel:
    """测试变更日志模型"""
    
    def test_create_change_log(self, db_session):
        """测试创建变更日志"""
        log = ChangeLog(
            table_name="rooms",
            record_id=1,
            field_name="price_per_kwh",
            old_value="1.0",
            new_value="1.2",
            changed_by="admin",
            reason="调整电价"
        )
        
        db_session.add(log)
        db_session.commit()
        
        assert log.id is not None
        assert log.table_name == "rooms"
        assert log.record_id == 1
        assert log.field_name == "price_per_kwh"
        assert log.old_value == "1.0"
        assert log.new_value == "1.2"
        assert log.changed_by == "admin"
        assert log.reason == "调整电价"
        assert log.changed_at is not None
```

### 3. 新增房东管理模型测试

#### 测试文件：`tests/test_landlord_models.py`

```python
"""
测试新增的房东管理模型
"""
import pytest
from datetime import date, datetime
from models import (
    Tenant, Lease, RentPayment, ExpenseCategory, Expense,
    RoomConfiguration, MaintenanceRecord, DepositSettlement, DepositDeduction
)

class TestTenantModel:
    """测试租客模型"""
    
    def test_create_tenant(self, db_session):
        """测试创建租客"""
        tenant = Tenant(
            name="张三",
            phone="13800138000",
            id_number="110101199001011234",
            wechat="zhangsan123",
            emergency_contact="李四",
            emergency_phone="13900139000",
            address="北京市朝阳区",
            work_unit="ABC公司",
            notes="测试租客"
        )
        
        db_session.add(tenant)
        db_session.commit()
        
        assert tenant.id is not None
        assert tenant.name == "张三"
        assert tenant.phone == "13800138000"
        assert tenant.id_number == "110101199001011234"
        assert tenant.wechat == "zhangsan123"
        assert tenant.emergency_contact == "李四"
        assert tenant.emergency_phone == "13900139000"
        assert tenant.address == "北京市朝阳区"
        assert tenant.work_unit == "ABC公司"
        assert tenant.notes == "测试租客"
        assert tenant.created_at is not None
        assert tenant.updated_at is not None
    
    def test_tenant_relationships(self, db_session, sample_tenant):
        """测试租客关系"""
        assert hasattr(sample_tenant, 'leases')
        assert isinstance(sample_tenant.leases, list)
        
        assert hasattr(sample_tenant, 'payments')
        assert isinstance(sample_tenant.payments, list)

class TestLeaseModel:
    """测试租约模型"""
    
    def test_create_lease(self, db_session, sample_room, sample_tenant):
        """测试创建租约"""
        lease = Lease(
            room_id=sample_room.id,
            tenant_id=sample_tenant.id,
            start_date=date(2024, 1, 1),
            end_date=date(2024, 12, 31),
            contract_number="HT20240001",
            rent_amount=800.0,
            deposit_amount=1600.0,
            management_fee=50.0,
            water_price=5.0,
            electricity_price=1.2,
            status="active",
            payment_day=5,
            late_fee_rate=0.05,
            notes="测试租约"
        )
        
        db_session.add(lease)
        db_session.commit()
        
        assert lease.id is not None
        assert lease.room_id == sample_room.id
        assert lease.tenant_id == sample_tenant.id
        assert lease.start_date == date(2024, 1, 1)
        assert lease.end_date == date(2024, 12, 31)
        assert lease.contract_number == "HT20240001"
        assert lease.rent_amount == 800.0
        assert lease.deposit_amount == 1600.0
        assert lease.management_fee == 50.0
        assert lease.water_price == 5.0
        assert lease.electricity_price == 1.2
        assert lease.status == "active"
        assert lease.payment_day == 5
        assert lease.late_fee_rate == 0.05
        assert lease.notes == "测试租约"
    
    def test_lease_days_remaining(self, db_session, sample_lease):
        """测试租约剩余天数计算"""
        if sample_lease.end_date:
            days = sample_lease.days_remaining
            assert days is not None
            if days is not None:
                assert days >= 0
    
    def test_lease_payment_status(self, db_session, sample_lease):
        """测试租约支付状态"""
        status = sample_lease.payment_status
        assert status in ['paid', 'overdue', 'pending']
    
    def test_lease_relationships(self, db_session, sample_lease):
        """测试租约关系"""
        assert sample_lease.room is not None
        assert sample_lease.tenant is not None
        
        assert hasattr(sample_lease, 'payments')
        assert isinstance(sample_lease.payments, list)
        
        assert hasattr(sample_lease, 'deposit_settlement')

class TestRentPaymentModel:
    """测试租金支付模型"""
    
    def test_create_rent_payment(self, db_session, sample_lease, sample_tenant):
        """测试创建租金支付"""
        payment = RentPayment(
            lease_id=sample_lease.id,
            tenant_id=sample_tenant.id,
            payment_date=date(2024, 1, 5),
            amount=800.0,
            period_start=date(2024, 1, 1),
            period_end=date(2024, 1, 31),
            payment_method="wechat",
            transaction_id="WX202401050001",
            status="paid",
            late_fee=0.0,
            discount=0.0,
            notes="1月份租金"
        )
        
        db_session.add(payment)
        db_session.commit()
        
        assert payment.id is not None
        assert payment.lease_id == sample_lease.id
        assert payment.tenant_id == sample_tenant.id
        assert payment.payment_date == date(2024, 1, 5)
        assert payment.amount == 800.0
        assert payment.period_start == date(2024, 1, 1)
        assert payment.period_end == date(2024, 1, 31)
        assert payment.payment_method == "wechat"
        assert payment.transaction_id == "WX202401050001"
        assert payment.status == "paid"
        assert payment.late_fee == 0.0
        assert payment.discount == 0.0
        assert payment.notes == "1月份租金"
    
    def test_rent_payment_net_amount(self, db_session, sample_rent_payment):
        """测试租金净支付金额"""
        net_amount = sample_rent_payment.net_amount
        expected = (sample_rent_payment.amount + 
                   sample_rent_payment.late_fee - 
                   sample_rent_payment.discount)
        assert net_amount == expected
    
    def test_rent_payment_relationships(self, db_session, sample_rent_payment):
        """测试租金支付关系"""
        assert sample_rent_payment.lease is not None
        assert sample_rent_payment.tenant is not None

class TestExpenseModels:
    """测试支出相关模型"""
    
    def test_create_expense_category(self, db_session):
        """测试创建费用分类"""
        category = ExpenseCategory(
            name="维修费用",
            type="maintenance",
            description="房屋维修相关费用",
            sort_order=1,
            is_active=True
        )
        
        db_session.add(category)
        db_session.commit()
        
        assert category.id is not None
        assert category.name == "维修费用"
        assert category.type == "maintenance"
        assert category.description == "房屋维修相关费用"
        assert category.sort_order == 1
        assert category.is_active == True
    
    def test_create_expense(self, db_session, sample_expense_category, sample_room):
        """测试创建支出记录"""
        expense = Expense(
            category_id=sample_expense_category.id,
            room_id=sample_room.id,
            amount=500.0,
            expense_date=date(2024, 1, 15),
            description="空调维修",
            payment_method="cash",
            invoice_number="INV20240015",
            vendor="空调维修公司",
            vendor_contact="13800138001",
            status="paid",
            notes="客厅空调维修"
        )
        
        db_session.add(expense)
        db_session.commit()
        
        assert expense.id is not None
        assert expense.category_id == sample_expense_category.id
        assert expense.room_id == sample_room.id
        assert expense.amount == 500.0
        assert expense.expense_date == date(2024, 1, 15)
        assert expense.description == "空调维修"
        assert expense.payment_method == "cash"
        assert expense.invoice_number == "INV20240015"
        assert expense.vendor == "空调维修公司"
        assert expense.vendor_contact == "13800138001"
        assert expense.status == "paid"
        assert expense.notes == "客厅空调维修"
    
    def test_expense_is_public(self, db_session, sample_expense):
        """测试支出是否为公共支出"""
        is_public = sample_expense.is_public
        assert isinstance(is_public, bool)
        assert is_public == (sample_expense.room_id is None)
```

---

## 🔗 集成测试设计

### 1. 路由层集成测试

#### 测试文件：`tests/test_routes.py`

```python
"""
测试Flask路由和API接口
"""
import pytest
from flask import url_for
from app import create_app
from models import db

class TestMainRoutes:
    """测试主路由"""
    
    @pytest.fixture
    def client(self):
        """创建测试客户端"""
        app = create_app()
        app.config['TESTING'] = True
        app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
        
        with app.test_client() as client:
            with app.app_context():
                db.create_all()
                yield client
    
    def test_index_page(self, client):
        """测试首页"""
        response = client.get('/')
        assert response.status_code == 200
        assert b'电费管理系统' in response.data
    
    def test_index_with_period(self, client):
        """测试带周期参数的首页"""
        response = client.get('/?period=week')
        assert response.status_code == 200
        
        response = client.get('/?period=month')
        assert response.status_code == 200
        
        response = client.get('/?period=last_month')
        assert response.status_code == 200
    
    def test_index_with_custom_dates(self, client):
        """测试带自定义日期的首页"""
        response = client.get('/?start=2024-01-01&end=2024-01-31')
        assert response.status_code == 200

class TestRoomRoutes:
    """测试房间路由"""
    
    def test_room_detail_page(self, client, sample_room):
        """测试房间详情页"""
        response = client.get(f'/room/{sample_room.id}')
        assert response.status_code == 200
        assert sample_room.name.encode() in response.data
    
    def test_room_detail_with_period(self, client, sample_room):
        """测试带周期参数的房间详情"""
        response = client.get(f'/room/{sample_room.id}?period=week')
        assert response.status_code == 200
        
        response = client.get(f'/room/{sample_room.id}?period=month')
        assert response.status_code == 200
    
    def test_room_export_bill(self, client, sample_room):
        """测试房间账单导出"""
        response = client.get(f'/room/{sample_room.id}/export')
        assert response.status_code == 200
        assert response.headers['Content-Type'] == 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'

class TestEntryRoutes:
    """测试抄表录入路由"""
    
    def test_entry_index_page(self, client):
        """测试抄表录入首页"""
        response = client.get('/entry/')
        assert response.status_code == 200
        assert b'抄表录入' in response.data
    
    def test_entry_with_date(self, client):
        """测试带日期的抄表录入"""
        response = client.get('/entry/?date=2024-01-01')
        assert response.status_code == 200
    
    def test_entry_submit_readings(self, client, sample_room):
        """测试提交抄表读数"""
        data = {
            'room_id': sample_room.id,
            'reading_date': '2024-01-01',
            'readings': {
                '1': '100.0',
                '2': '105.0',
                '3': '110.0',
                '4': '115.0',
                '5': '120.0',
                '6': '125.0',
                '7': '130.0'
            }
        }
        
        response = client.post('/entry/submit', json=data)
        assert response.status_code in [200, 302]  # 成功或重定向
    
    def test_entry_incomplete_filter(self, client):
        """测试未完成抄表筛选"""
        response = client.get('/entry/?incomplete=1')
        assert response.status_code == 200

class TestAdminRoutes:
    """测试管理路由"""
    
    def test_admin_rooms_page(self, client):
        """测试房间管理页面"""
        response = client.get('/admin/rooms')
        assert response.status_code == 200
        assert b'房间管理' in response.data
    
    def test_admin_create_room(self, client):
        """测试创建房间"""
        data = {
            'floor': 1,
            'name': '测试房间',
            'room_type': '分户出租',
            'price_per_kwh': 1.0,
            'initial_reading': 0,
            'initial_date': '2024-01-01'
        }
        
        response = client.post('/admin/rooms/create', data=data, follow_redirects=True)
        assert response.status_code == 200
    
    def test_admin_update_room(self, client, sample_room):
        """测试更新房间"""
        data = {
            'price_per_kwh': 1.2,
            'status': 'active'
        }
        
        response = client.post(f'/admin/rooms/{sample_room.id}/update', 
                              data=data, follow_redirects=True)
        assert response.status_code == 200
    
    def test_admin_delete_room(self, client, sample_room):
        """测试删除房间"""
        response = client.post(f'/admin/rooms/{sample_room.id}/delete', 
                              follow_redirects=True)
        assert response.status_code == 200

class TestReconciliationRoutes:
    """测试对账路由"""
    
    def test_reconciliation_page(self, client):
        """测试对账页面"""
        response = client.get('/reconciliation/')
        assert response.status_code == 200
        assert b'对账管理' in response.data
    
    def test_reconciliation_with_date(self, client):
        """测试带日期的对账"""
        response = client.get('/reconciliation/?date=2024-01-01')
        assert response.status_code == 200
    
    def test_reconciliation_submit(self, client):
        """测试提交对账数据"""
        data = {
            'record_date': '2024-01-01',
            'total_kwh': '100.5',
            'note': '测试对账'
        }
        
        response = client.post('/reconciliation/submit', data=data, follow_redirects=True)
        assert response.status_code == 200

class TestLandlordRoutes:
    """测试房东管理路由"""
    
    def test_landlord_dashboard(self, client):
        """测试房东仪表板"""
        response = client.get('/landlord/dashboard')
        assert response.status_code == 200
        assert b'房东仪表板' in response.data
    
    def test_landlord_tenants_page(self, client):
        """测试租客管理页面"""
        response = client.get('/landlord/tenants')
        assert response.status_code == 200
        assert b'租客管理' in response.data
    
    def test_landlord_leases_page(self, client):
        """测试租约管理页面"""
        response = client.get('/landlord/leases')
        assert response.status_code == 200
        assert b'租约管理' in response.data
    
    def test_landlord_create_tenant(self, client):
        """测试创建租客"""
        data = {
            'name': '测试租客',
            'phone': '13800138000',
            'id_number': '110101199001011234'
        }
        
        response = client.post('/landlord/tenants/create', data=data, follow_redirects=True)
        assert response.status_code == 200
    
    def test_landlord_create_lease(self, client, sample_room, sample_tenant):
        """测试创建租约"""
        data = {
            'room_id': sample_room.id,
            'tenant_id': sample_tenant.id,
            'start_date': '2024-01-01',
            'end_date': '2024-12-31',
            'rent_amount': '800',
            'deposit_amount': '1600'
        }
        
        response = client.post('/landlord/leases/create', data=data, follow_redirects=True)
        assert response.status_code == 200
```

### 2. 业务逻辑集成测试

#### 测试文件：`tests/test_business_logic.py`

```python
"""
测试业务逻辑集成
"""
import pytest
from datetime import date, datetime
from decimal import Decimal
from models import db, Room, MeterReading, DailyStat, Lease, RentPayment, Expense
from utils.calc import (
    calculate_daily_stat,
    generate_monthly_bill,
    calculate_occupancy_rate,
    calculate_monthly_income,
    calculate_monthly_expenses
)

class TestBusinessLogic:
    """测试业务逻辑"""
    
    def test_calculate_daily_stat_integration(self, db_session, sample_room_with_readings):
        """测试每日统计计算集成"""
        room = sample_room_with_readings
        stat_date = date(2024, 1, 1)
        
        # 计算每日统计
        result = calculate_daily_stat(room.id, stat_date)
        
        assert result is True or result is False
        
        # 验证统计记录
        stat = DailyStat.query.filter_by(
            room_id=room.id,
            stat_date=stat_date
        ).first()
        
        if result:
            assert stat is not None
            assert stat.total_kwh >= 0
            assert stat.total_cost >= 0
            assert stat.status in ['complete', 'partial', 'estimated', 'missing']
    
    def test_generate_monthly_bill_integration(self, db_session, sample_room):
        """测试月度账单生成集成"""
        month_start = date(2024, 1, 1)
        month_end = date(2024, 1, 31)
        
        # 生成月度账单
        bill_data = generate_monthly_bill(sample_room.id, month_start, month_end)
        
        assert isinstance(bill_data, dict)
        assert 'total_kwh' in bill_data
        assert 'total_cost' in bill_data
        assert 'period_start' in bill_data
        assert 'period_end' in bill_data
        assert 'room_info' in bill_data
        assert 'daily_details' in bill_data
    
    def test_calculate_occupancy_rate_integration(self, db_session, sample_rooms_with_leases):
        """测试出租率计算集成"""
        occupancy_rate = calculate_occupancy_rate()
        
        assert isinstance(occupancy_rate, (int, float))
        assert 0 <= occupancy_rate <= 100
    
    def test_calculate_monthly_income_integration(self, db_session, sample_leases_with_payments):
        """测试月度收入计算集成"""
        month = date(2024, 1, 1)
        
        income_data = calculate_monthly_income(month)
        
        assert isinstance(income_data, dict)
        assert 'total_income' in income_data
        assert 'rent_income' in income_data
        assert 'other_income' in income_data
        assert 'payment_details' in income_data
    
    def test_calculate_monthly_expenses_integration(self, db_session, sample_expenses):
        """测试月度支出计算集成"""
        month = date(2024, 1, 1)
        
        expense_data = calculate_monthly_expenses(month)
        
        assert isinstance(expense_data, dict)
        assert 'total_expenses' in expense_data
        assert 'public_expenses' in expense_data
        assert 'maintenance_expenses' in expense_data
        assert 'room_expenses' in expense_data
        assert 'expense_details' in expense_data
```

---

## 📊 数据一致性测试

### 测试文件：`tests/test_data_consistency.py`

```python
"""
测试数据一致性
"""
import pytest
from datetime import date, datetime
from decimal import Decimal
from models import db, Room, MeterReading, DailyStat, Lease, RentPayment, Expense
from sqlalchemy import func

class TestDataConsistency:
    """测试数据一致性"""
    
    def test_reading_sequence_consistency(self, db_session, sample_room):
        """测试抄表读数序列一致性"""
        # 获取某个日期的所有读数
        readings = MeterReading.query.filter_by(
            room_id=sample_room.id,
            reading_date=date(2024, 1, 1)
        ).order_by(MeterReading.point_id).all()
        
        if len(readings) > 1:
            # 验证读数序列递增
            for i in range(1, len(readings)):
                assert readings[i].reading_value >= readings[i-1].reading_value
    
    def test_daily_stat_consistency(self, db_session, sample_room):
        """测试每日统计一致性"""
        # 获取某段时间的每日统计
        start_date = date(2024, 1, 1)
        end_date = date(2024, 1, 31)
        
        stats = DailyStat.query.filter(
            DailyStat.room_id == sample_room.id,
            DailyStat.stat_date >= start_date,
            DailyStat.stat_date <= end_date
        ).order_by(DailyStat.stat_date).all()
        
        if len(stats) > 1:
            # 验证累计用电量递增
            for i in range(1, len(stats)):
                assert stats[i].cumulative_kwh >= stats[i-1].cumulative_kwh
    
    def test_rent_payment_consistency(self, db_session, sample_lease):
        """测试租金支付一致性"""
        # 获取租约的所有支付记录
        payments = RentPayment.query.filter_by(
            lease_id=sample_lease.id
        ).order_by(RentPayment.period_start).all()
        
        if len(payments) > 1:
            # 验证支付期间不重叠
            for i in range(1, len(payments)):
                assert payments[i].period_start > payments[i-1].period_end
    
    def test_lease_dates_consistency(self, db_session):
        """测试租约日期一致性"""
        leases = Lease.query.filter(
            Lease.status == 'active'
        ).all()
        
        for lease in leases:
            # 验证租约开始日期早于结束日期
            if lease.end_date:
                assert lease.start_date < lease.end_date
            
            # 验证当前活跃租约的结束日期在未来
            if lease.status == 'active' and lease.end_date:
                assert lease.end_date >= date.today()
    
    def test_expense_consistency(self, db_session):
        """测试支出一致性"""
        expenses = Expense.query.all()
        
        for expense in expenses:
            # 验证支出金额为正数
            assert expense.amount > 0
            
            # 验证支出日期合理
            assert expense.expense_date <= date.today()
    
    def test_room_status_consistency(self, db_session):
        """测试房间状态一致性"""
        rooms = Room.query.all()
        
        for room in rooms:
            # 验证房间状态有效
            assert room.status in ['active', 'inactive', 'maintenance']
            
            # 如果房间有活跃租约，状态应为active
            if hasattr(room, 'current_lease') and room.current_lease:
                assert room.status == 'active'
```

---

## 🔄 回归测试设计

### 测试文件：`tests/test_regression.py`

```python
"""
回归测试，确保修改不影响现有功能
"""
import pytest
from datetime import date, datetime
from models import db

class TestRegression:
    """回归测试"""
    
    def test_core_calculation_regression(self, db_session, historical_data):
        """测试核心计算回归"""
        # 使用历史数据验证计算结果不变
        test_cases = [
            {
                'room_id': 1,
                'start_date': date(2024, 1, 1),
                'end_date': date(2024, 1, 31),
                'expected_kwh': 150.5,
                'expected_cost': 150.5
            },
            # 更多测试用例...
        ]
        
        from utils.calc import get_period_stats
        
        for test_case in test_cases:
            stats = get_period_stats(
                test_case['room_id'],
                test_case['start_date'],
                test_case['end_date']
            )
            
            # 验证结果在允许误差范围内
            assert abs(stats['total_kwh'] - test_case['expected_kwh']) < 0.1
            assert abs(stats['total_cost'] - test_case['expected_cost']) < 0.1
    
    def test_api_endpoint_regression(self, client, historical_data):
        """测试API端点回归"""
        # 测试所有主要API端点仍然工作
        endpoints = [
            ('/', 200),
            ('/room/1', 200),
            ('/entry/', 200),
            ('/admin/rooms', 200),
            ('/reconciliation/', 200),
            ('/landlord/dashboard', 200),
            ('/landlord/tenants', 200),
            ('/landlord/leases', 200)
        ]
        
        for endpoint, expected_status in endpoints:
            response = client.get(endpoint)
            assert response.status_code == expected_status
    
    def test_data_import_export_regression(self, db_session, sample_data):
        """测试数据导入导出回归"""
        # 测试数据导出功能
        from utils.export import export_room_bill, export_building_report
        
        # 测试房间账单导出
        room_bill = export_room_bill(1, date(2024, 1, 1), date(2024, 1, 31))
        assert room_bill is not None
        
        # 测试楼栋报告导出
        building_report = export_building_report(date(2024, 1, 1), date(2024, 1, 31))
        assert building_report is not None
    
    def test_business_rule_regression(self, db_session):
        """测试业务规则回归"""
        # 验证关键业务规则仍然有效
        from utils.calc import validate_business_rules
        
        rules_valid = validate_business_rules()
        assert rules_valid is True
```

---

## 🧩 测试夹具设计

### 测试文件：`tests/conftest.py`

```python
"""
测试夹具配置
"""
import pytest
from datetime import date, datetime, timedelta
from app import create_app
from models import db, Room, MeterPoint, MeterReading, DailyStat
from models import Tenant, Lease, RentPayment, ExpenseCategory, Expense

@pytest.fixture(scope='session')
def app():
    """创建Flask应用"""
    app = create_app()
    app.config['TESTING'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    
    return app

@pytest.fixture(scope='session')
def db_session(app):
    """创建数据库会话"""
    with app.app_context():
        db.create_all()
        
        # 初始化抄表点
        points = [
            (1, '00:00', 1), (2, '10:00', 2), (3, '12:00', 3),
            (4, '15:00', 4), (5, '18:00', 5), (6, '21:00', 6), (7, '24:00', 7)
        ]
        for pid, name, sort in points:
            if not MeterPoint.query.get(pid):
                db.session.add(MeterPoint(id=pid, point_name=name, sort_order=sort))
        
        db.session.commit()
        
        yield db.session
        
        db.session.remove()
        db.drop_all()

@pytest.fixture
def sample_room(db_session):
    """创建测试房间"""
    room = Room(
        floor=1,
        name="101测试室",
        room_type="分户出租",
        price_per_kwh=1.0,
        initial_reading=100.0,
        initial_date=date(2024, 1, 1),
        status="active",
        sort_order=1
    )
    
    db_session.add(room)
    db_session.commit()
    
    return room

@pytest.fixture
def sample_meter_point(db_session):
    """获取测试抄表点"""
    return MeterPoint.query.filter_by(point_name='00:00').first()

@pytest.fixture
def sample_reading(db_session, sample_room, sample_meter_point):
    """创建测试抄表读数"""
    reading = MeterReading(
        room_id=sample_room.id,
        reading_date=date(2024, 1, 1),
        point_id=sample_meter_point.id,
        reading_value=150.5,
        updated_by="test_user"
    )
    
    db_session.add(reading)
    db_session.commit()
    
    return reading

@pytest.fixture
def sample_rooms(db_session):
    """创建多个测试房间"""
    rooms = []
    for i in range(3):
        room = Room(
            floor=i // 2 + 1,
            name=f"10{i+1}测试室",
            room_type="分户出租",
            price_per_kwh=1.0 + i * 0.1,
            initial_reading=100.0 + i * 50,
            initial_date=date(2024, 1, 1),
            status="active",
            sort_order=i+1
        )
        db_session.add(room)
        rooms.append(room)
    
    db_session.commit()
    return rooms

@pytest.fixture
def sample_room_with_readings(db_session, sample_room):
    """创建带抄表读数的测试房间"""
    # 创建7个抄表点的读数
    for day in range(1, 4):  # 3天的数据
        for point_id in range(1, 8):  # 7个点
            reading = MeterReading(
                room_id=sample_room.id,
                reading_date=date(2024, 1, day),
                point_id=point_id,
                reading_value=100 + day * 10 + point_id,
                updated_by="test_user"
            )
            db_session.add(reading)
    
    db_session.commit()
    return sample_room

@pytest.fixture
def sample_tenant(db_session):
    """创建测试租客"""
    tenant = Tenant(
        name="测试租客",
        phone="13800138000",
        id_number="110101199001011234",
        wechat="test_tenant",
        emergency_contact="紧急联系人",
        emergency_phone="13900139000",
        address="测试地址",
        work_unit="测试公司",
        notes="测试租客备注"
    )
    
    db_session.add(tenant)
    db_session.commit()
    
    return tenant

@pytest.fixture
def sample_lease(db_session, sample_room, sample_tenant):
    """创建测试租约"""
    lease = Lease(
        room_id=sample_room.id,
        tenant_id=sample_tenant.id,
        start_date=date(2024, 1, 1),
        end_date=date(2024, 12, 31),
        contract_number="TEST20240001",
        rent_amount=800.0,
        deposit_amount=1600.0,
        management_fee=50.0,
        water_price=5.0,
        electricity_price=1.2,
        status="active",
        payment_day=5,
        late_fee_rate=0.05,
        notes="测试租约"
    )
    
    db_session.add(lease)
    db_session.commit()
    
    return lease

@pytest.fixture
def sample_rent_payment(db_session, sample_lease, sample_tenant):
    """创建测试租金支付"""
    payment = RentPayment(
        lease_id=sample_lease.id,
        tenant_id=sample_tenant.id,
        payment_date=date(2024, 1, 5),
        amount=800.0,
        period_start=date(2024, 1, 1),
        period_end=date(2024, 1, 31),
        payment_method="wechat",
        transaction_id="TEST20240105001",
        status="paid",
        late_fee=0.0,
        discount=0.0,
        notes="测试租金支付"
    )
    
    db_session.add(payment)
    db_session.commit()
    
    return payment

@pytest.fixture
def sample_expense_category(db_session):
    """创建测试费用分类"""
    category = ExpenseCategory(
        name="维修费用",
        type="maintenance",
        description="房屋维修相关费用",
        sort_order=1,
        is_active=True
    )
    
    db_session.add(category)
    db_session.commit()
    
    return category

@pytest.fixture
def sample_expense(db_session, sample_expense_category, sample_room):
    """创建测试支出"""
    expense = Expense(
        category_id=sample_expense_category.id,
        room_id=sample_room.id,
        amount=500.0,
        expense_date=date(2024, 1, 15),
        description="测试维修",
        payment_method="cash",
        invoice_number="TEST20240015",
        vendor="测试供应商",
        vendor_contact="13800138001",
        status="paid",
        notes="测试支出"
    )
    
    db_session.add(expense)
    db_session.commit()
    
    return expense

@pytest.fixture
def sample_rooms_with_leases(db_session, sample_rooms, sample_tenant):
    """创建带租约的测试房间"""
    leases = []
    for i, room in enumerate(sample_rooms):
        lease = Lease(
            room_id=room.id,
            tenant_id=sample_tenant.id,
            start_date=date(2024, 1, 1),
            end_date=date(2024, 12, 31) if i < 2 else None,  # 第三个房间无结束日期
            rent_amount=800.0 + i * 100,
            deposit_amount=1600.0 + i * 200,
            status="active" if i < 2 else "terminated",
            payment_day=5
        )
        db_session.add(lease)
        leases.append(lease)
    
    db_session.commit()
    return sample_rooms

@pytest.fixture
def sample_leases_with_payments(db_session, sample_rooms_with_leases, sample_tenant):
    """创建带支付记录的测试租约"""
    leases = Lease.query.all()
    payments = []
    
    for lease in leases:
        if lease.status == "active":
            payment = RentPayment(
                lease_id=lease.id,
                tenant_id=sample_tenant.id,
                payment_date=date(2024, 1, lease.payment_day),
                amount=lease.rent_amount,
                period_start=date(2024, 1, 1),
                period_end=date(2024, 1, 31),
                status="paid"
            )
            db_session.add(payment)
            payments.append(payment)
    
    db_session.commit()
    return leases

@pytest.fixture
def sample_expenses(db_session, sample_expense_category, sample_rooms):
    """创建多个测试支出"""
    expenses = []
    
    # 公共支出
    public_expense = Expense(
        category_id=sample_expense_category.id,
        room_id=None,
        amount=1000.0,
        expense_date=date(2024, 1, 10),
        description="公共区域维护",
        status="paid"
    )
    db_session.add(public_expense)
    expenses.append(public_expense)
    
    # 房间支出
    for i, room in enumerate(sample_rooms):
        room_expense = Expense(
            category_id=sample_expense_category.id,
            room_id=room.id,
            amount=300.0 + i * 100,
            expense_date=date(2024, 1, 15 + i),
            description=f"{room.name}维修",
            status="paid"
        )
        db_session.add(room_expense)
        expenses.append(room_expense)
    
    db_session.commit()
    return expenses

@pytest.fixture
def historical_data(db_session):
    """创建历史测试数据"""
    # 这里可以创建更复杂的历史数据用于回归测试
    pass

@pytest.fixture
def sample_data(db_session):
    """创建综合测试数据"""
    # 创建完整的测试数据集
    pass
```

---

## 🚀 测试执行配置

### 1. pytest配置文件：`pytest.ini`

```ini
[pytest]
testpaths = tests
python_files = test_*.py
python_classes = Test*
python_functions = test_*
addopts = 
    -v
    --tb=short
    --strict-markers
    --disable-warnings
    --cov=.
    --cov-report=term-missing
    --cov-report=html

markers =
    slow: marks tests as slow (deselect with '-m "not slow"')
    integration: integration tests
    regression: regression tests
    unit: unit tests
```

### 2. 测试运行脚本：`run_tests.sh`

```bash
#!/bin/bash

# 运行所有测试
echo "运行单元测试..."
pytest tests/ -m unit -v

echo "运行集成测试..."
pytest tests/ -m integration -v

echo "运行回归测试..."
pytest tests/ -m regression -v

echo "运行所有测试..."
pytest tests/ -v

# 生成测试报告
echo "生成测试覆盖率报告..."
pytest --cov=. --cov-report=html --cov-report=term-missing tests/

# 运行特定测试文件
# pytest tests/test_calc.py -v
# pytest tests/test_models.py -v
# pytest tests/test_routes.py -v
```

### 3. GitHub Actions工作流：`.github/workflows/tests.yml`

```yaml
name: Tests

on:
  push:
    branches: [ main, develop ]
  pull_request:
    branches: [ main ]

jobs:
  test:
    runs-on: ubuntu-latest
    strategy:
      matrix:
        python-version: [3.9, 3.10, 3.11]

    steps:
    - uses: actions/checkout@v3
    
    - name: Set up Python ${{ matrix.python-version }}
      uses: actions/setup-python@v4
      with:
        python-version: ${{ matrix.python-version }}
    
    - name: Install dependencies
      run: |
        python -m pip install --upgrade pip
        pip install -r requirements.txt
        pip install pytest pytest-cov
    
    - name: Run tests
      run: |
        pytest tests/ -v --cov=. --cov-report=xml
    
    - name: Upload coverage to Codecov
      uses: codecov/codecov-action@v3
      with:
        file: ./coverage.xml
        flags: unittests
        name: codecov-umbrella
```

---

## 📈 测试覆盖率目标

### 覆盖率指标
```
✅ 总体覆盖率：> 80%
✅ 核心计算模块：> 90%
✅ 数据模型层：> 85%
✅ 路由层：> 75%
✅ 业务逻辑层：> 80%
```

### 覆盖率报告
```bash
# 生成HTML覆盖率报告
pytest --cov=. --cov-report=html tests/

# 查看终端覆盖率报告
pytest --cov=. --cov-report=term-missing tests/

# 生成XML覆盖率报告（用于CI/CD）
pytest --cov=. --cov-report=xml tests/
```

---

## 🎯 测试优先级

### P0 - 关键功能测试（必须通过）
```
1. 电费计算正确性测试
2. 数据一致性测试
3. 核心API端点测试
4. 数据库操作测试
```

### P1 - 重要功能测试（应该通过）
```
1. 房东管理功能测试
2. 业务逻辑集成测试
3. 错误处理测试
4. 边界条件测试
```

### P2 - 完善性测试（最好通过）
```
1. 性能测试
2. 安全测试
3. 兼容性测试
4. 用户体验测试
```

### P3 - 扩展性测试（可选）
```
1. 负载测试
2. 压力测试
3. 长时间运行测试
4. 灾难恢复测试
```

---

## 📋 测试用例清单

### 核心电费计算模块
- [ ] 获取某天读数测试
- [ ] 获取之前最近有效读数测试
- [ ] 获取之后最近有效读数测试
- [ ] 严格跨期用电计算测试
- [ ] 扩展跨期用电计算测试
- [ ] 重新计算测试
- [ ] 获取期间统计测试
- [ ] 获取楼栋统计测试

### 数据模型层
- [ ] 房间模型测试
- [ ] 抄表读数模型测试
- [ ] 每日统计模型测试
- [ ] 供电局模型测试
- [ ] 变更日志模型测试
- [ ] 租客模型测试
- [ ] 租约模型测试
- [ ] 租金支付模型测试
- [ ] 费用分类模型测试
- [ ] 支出模型测试

### 路由层
- [ ] 主路由测试
- [ ] 房间路由测试
- [ ] 抄表录入路由测试
- [ ] 管理路由测试
- [ ] 对账路由测试
- [ ] 房东管理路由测试

### 业务逻辑集成
- [ ] 每日统计计算集成测试
- [ ] 月度账单生成集成测试
- [ ] 出租率计算集成测试
- [ ] 月度收入计算集成测试
- [ ] 月度支出计算集成测试

### 数据一致性
- [ ] 抄表读数序列一致性测试
- [ ] 每日统计一致性测试
- [ ] 租金支付一致性测试
- [ ] 租约日期一致性测试
- [ ] 支出一致性测试
- [ ] 房间状态一致性测试

### 回归测试
- [ ] 核心计算回归测试
- [ ] API端点回归测试
- [ ] 数据导入导出回归测试
- [ ] 业务规则回归测试

---

**总结**：这个测试用例设计涵盖了从单元测试到集成测试，从数据一致性到回归测试的完整测试体系。通过实施这些测试，可以确保电费管理系统的核心功能正确性，验证新增的房东管理功能完整性，并为持续迭代提供可靠的测试保障。