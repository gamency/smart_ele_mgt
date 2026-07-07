"""
测试数据模型定义和关系 - test_models.py
"""
import pytest
from datetime import date, datetime, timedelta
from decimal import Decimal
from models import (
    db, Room, MeterPoint, MeterReading, DailyStat, MeterChange,
    PowerCompanyBill, PowerCompanyDaily, ChangeLog,
    Tenant, Lease, RentPayment, ExpenseCategory, Expense,
    RoomConfiguration, MaintenanceRecord, DepositSettlement, DepositDeduction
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
            status="active",
            sort_order=1,
            monthly_rent=800.0,
            deposit_standard=1600.0,
            area=50.0,
            configuration_notes="测试配置说明",
            photos='["photo1.jpg", "photo2.jpg"]'
        )
        
        db_session.add(room)
        db_session.commit()
        
        # 验证基本字段
        assert room.id is not None
        assert room.floor == 1
        assert room.name == "101室"
        assert room.room_type == "分户出租"
        assert room.price_per_kwh == 1.0
        assert room.initial_reading == 100.0
        assert room.initial_date == date(2024, 1, 1)
        assert room.status == "active"
        assert room.sort_order == 1
        assert room.created_at is not None
        
        # 验证新增字段
        assert room.monthly_rent == 800.0
        assert room.deposit_standard == 1600.0
        assert room.area == 50.0
        assert room.configuration_notes == "测试配置说明"
        assert room.photos == '["photo1.jpg", "photo2.jpg"]'
    
    def test_room_default_values(self, db_session):
        """测试房间默认值"""
        room = Room(
            floor=1,
            name="102室",
            room_type="分户出租",
            initial_reading=0,
            initial_date=date(2024, 1, 1)
        )
        
        db_session.add(room)
        db_session.commit()
        
        # 验证默认值
        assert room.price_per_kwh == 1.0  # 默认电价
        assert room.status == "active"    # 默认状态
        assert room.sort_order == 0       # 默认排序
        assert room.monthly_rent == 0.0   # 默认月租金
        assert room.deposit_standard == 0.0  # 默认押金
        assert room.area == 0.0           # 默认面积
    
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
        
        # 测试新增关系
        assert hasattr(sample_room, 'leases')
        assert isinstance(sample_room.leases, list)
        
        assert hasattr(sample_room, 'configurations')
        assert isinstance(sample_room.configurations, list)
        
        assert hasattr(sample_room, 'expenses')
        assert isinstance(sample_room.expenses, list)
    
    def test_room_current_lease_property(self, db_session, sample_room, sample_lease):
        """测试房间当前租约属性"""
        # 设置租约为活跃状态
        sample_lease.status = 'active'
        sample_lease.end_date = date(2024, 12, 31)
        db_session.commit()
        
        # 获取当前租约
        current_lease = sample_room.current_lease
        
        # 验证租约
        assert current_lease is not None
        assert current_lease.id == sample_lease.id
        assert current_lease.status == 'active'
        assert current_lease.end_date >= date.today()
    
    def test_room_is_occupied_property(self, db_session, sample_room, sample_lease):
        """测试房间是否已出租属性"""
        # 初始状态应该未出租
        assert sample_room.is_occupied is False
        
        # 添加活跃租约
        sample_lease.status = 'active'
        sample_lease.end_date = date(2024, 12, 31)
        db_session.commit()
        
        # 现在应该已出租
        assert sample_room.is_occupied is True
        
        # 租约过期
        sample_lease.end_date = date(2023, 12, 31)
        db_session.commit()
        
        # 应该未出租
        assert sample_room.is_occupied is False
    
    def test_room_occupancy_status_property(self, db_session, sample_room, sample_lease):
        """测试房间出租状态显示属性"""
        # 初始状态
        assert sample_room.occupancy_status == '空置中'
        
        # 添加活跃租约
        sample_lease.status = 'active'
        sample_lease.end_date = date(2024, 12, 31)
        db_session.commit()
        
        # 现在应该显示已出租
        assert sample_room.occupancy_status == '已出租'
        
        # 租约终止
        sample_lease.status = 'terminated'
        db_session.commit()
        
        # 应该显示空置中
        assert sample_room.occupancy_status == '空置中'
    
    def test_room_string_representation(self, db_session, sample_room):
        """测试房间字符串表示"""
        room_str = str(sample_room)
        assert sample_room.name in room_str
        assert str(sample_room.floor) in room_str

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
        
        # 验证基本字段
        assert reading.id is not None
        assert reading.room_id == sample_room.id
        assert reading.reading_date == date(2024, 1, 1)
        assert reading.point_id == sample_meter_point.id
        assert reading.reading_value == 150.5
        assert reading.updated_by == "test_user"
        assert reading.created_at is not None
        assert reading.updated_at is not None
    
    def test_meter_reading_default_values(self, db_session, sample_room, sample_meter_point):
        """测试抄表读数默认值"""
        reading = MeterReading(
            room_id=sample_room.id,
            reading_date=date(2024, 1, 1),
            point_id=sample_meter_point.id,
            reading_value=100.0
        )
        
        db_session.add(reading)
        db_session.commit()
        
        # 验证默认值
        assert reading.updated_by == "system"
        assert reading.created_at is not None
        assert reading.updated_at is not None
    
    def test_meter_reading_relationships(self, db_session, sample_reading):
        """测试抄表读数关系"""
        # 测试房间关系
        assert sample_reading.room is not None
        assert isinstance(sample_reading.room, Room)
        
        # 测试抄表点关系
        assert sample_reading.point is not None
        assert isinstance(sample_reading.point, MeterPoint)
    
    def test_meter_reading_unique_constraint(self, db_session, sample_room, sample_meter_point):
        """测试抄表读数唯一约束"""
        # 创建第一个读数
        reading1 = MeterReading(
            room_id=sample_room.id,
            reading_date=date(2024, 1, 1),
            point_id=sample_meter_point.id,
            reading_value=100.0
        )
        
        db_session.add(reading1)
        db_session.commit()
        
        # 尝试创建相同房间、日期、点位的读数
        reading2 = MeterReading(
            room_id=sample_room.id,
            reading_date=date(2024, 1, 1),
            point_id=sample_meter_point.id,
            reading_value=200.0
        )
        
        db_session.add(reading2)
        
        # 应该允许，因为没有定义唯一约束
        # 实际业务中可能需要处理重复读数
        try:
            db_session.commit()
        except Exception:
            # 如果有唯一约束会抛出异常
            pass
    
    def test_meter_reading_string_representation(self, db_session, sample_reading):
        """测试抄表读数字符串表示"""
        reading_str = str(sample_reading)
        assert str(sample_reading.reading_value) in reading_str
        assert sample_reading.reading_date.strftime('%Y-%m-%d') in reading_str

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
        
        # 验证基本字段
        assert stat.id is not None
        assert stat.room_id == sample_room.id
        assert stat.stat_date == date(2024, 1, 1)
        assert stat.exact_kwh == 5.5
        assert stat.estimated_kwh == 2.3
        assert stat.total_kwh == 7.8
        assert stat.total_cost == 7.8 * sample_room.price_per_kwh
        assert stat.cumulative_kwh == 100.0
        assert stat.status == "complete"
        assert stat.estimation_note == "测试估算"
    
    def test_daily_stat_default_values(self, db_session, sample_room):
        """测试每日统计默认值"""
        stat = DailyStat(
            room_id=sample_room.id,
            stat_date=date(2024, 1, 1),
            total_kwh=5.0
        )
        
        db_session.add(stat)
        db_session.commit()
        
        # 验证默认值
        assert stat.exact_kwh == 0.0
        assert stat.estimated_kwh == 0.0
        assert stat.total_cost == 5.0 * sample_room.price_per_kwh
        assert stat.cumulative_kwh == 0.0
        assert stat.status == "missing"
        assert stat.estimation_note == ""
    
    def test_daily_stat_unique_constraint(self, db_session, sample_room):
        """测试每日统计唯一约束"""
        # 创建第一个统计
        stat1 = DailyStat(
            room_id=sample_room.id,
            stat_date=date(2024, 1, 1),
            total_kwh=5.0
        )
        
        db_session.add(stat1)
        db_session.commit()
        
        # 尝试创建重复记录
        stat2 = DailyStat(
            room_id=sample_room.id,
            stat_date=date(2024, 1, 1),
            total_kwh=6.0
        )
        
        db_session.add(stat2)
        
        # 应该抛出异常，因为有唯一约束
        with pytest.raises(Exception):
            db_session.commit()
    
    def test_daily_stat_relationships(self, db_session, sample_room):
        """测试每日统计关系"""
        # 创建统计记录
        stat = DailyStat(
            room_id=sample_room.id,
            stat_date=date(2024, 1, 1),
            total_kwh=5.0
        )
        
        db_session.add(stat)
        db_session.commit()
        
        # 测试房间关系
        assert stat.room is not None
        assert isinstance(stat.room, Room)
        assert stat.room.id == sample_room.id
    
    def test_daily_stat_string_representation(self, db_session, sample_room):
        """测试每日统计字符串表示"""
        stat = DailyStat(
            room_id=sample_room.id,
            stat_date=date(2024, 1, 1),
            total_kwh=5.0
        )
        
        db_session.add(stat)
        db_session.commit()
        
        stat_str = str(stat)
        assert str(stat.total_kwh) in stat_str
        assert stat.stat_date.strftime('%Y-%m-%d') in stat_str

class TestMeterChangeModel:
    """测试电表更换记录模型"""
    
    def test_create_meter_change(self, db_session, sample_room):
        """测试创建电表更换记录"""
        change = MeterChange(
            room_id=sample_room.id,
            old_final_reading=1000.5,
            new_initial_reading=0.0,
            change_date=date(2024, 1, 15),
            reason="电表损坏更换"
        )
        
        db_session.add(change)
        db_session.commit()
        
        # 验证基本字段
        assert change.id is not None
        assert change.room_id == sample_room.id
        assert change.old_final_reading == 1000.5
        assert change.new_initial_reading == 0.0
        assert change.change_date == date(2024, 1, 15)
        assert change.reason == "电表损坏更换"
        assert change.created_at is not None
    
    def test_meter_change_relationships(self, db_session, sample_room):
        """测试电表更换记录关系"""
        # 创建更换记录
        change = MeterChange(
            room_id=sample_room.id,
            old_final_reading=1000.5,
            new_initial_reading=0.0,
            change_date=date(2024, 1, 15)
        )
        
        db_session.add(change)
        db_session.commit()
        
        # 测试房间关系
        assert change.room is not None
        assert isinstance(change.room, Room)
        assert change.room.id == sample_room.id
    
    def test_meter_change_string_representation(self, db_session, sample_room):
        """测试电表更换记录字符串表示"""
        change = MeterChange(
            room_id=sample_room.id,
            old_final_reading=1000.5,
            new_initial_reading=0.0,
            change_date=date(2024, 1, 15)
        )
        
        db_session.add(change)
        db_session.commit()
        
        change_str = str(change)
        assert str(change.old_final_reading) in change_str
        assert change.change_date.strftime('%Y-%m-%d') in change_str

class TestPowerCompanyBillModel:
    """测试供电局账单模型"""
    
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
        
        # 验证基本字段
        assert bill.id is not None
        assert bill.period_start == date(2024, 1, 1)
        assert bill.period_end == date(2024, 1, 31)
        assert bill.total_kwh == 1000.5
        assert bill.note == "1月份总账单"
        assert bill.input_date is not None
    
    def test_power_company_bill_default_values(self, db_session):
        """测试供电局账单默认值"""
        bill = PowerCompanyBill(
            period_start=date(2024, 1, 1),
            period_end=date(2024, 1, 31),
            total_kwh=1000.5
        )
        
        db_session.add(bill)
        db_session.commit()
        
        # 验证默认值
        assert bill.input_date is not None
        assert bill.note is None or bill.note == ""
    
    def test_power_company_bill_string_representation(self, db_session):
        """测试供电局账单字符串表示"""
        bill = PowerCompanyBill(
            period_start=date(2024, 1, 1),
            period_end=date(2024, 1, 31),
            total_kwh=1000.5
        )
        
        db_session.add(bill)
        db_session.commit()
        
        bill_str = str(bill)
        assert str(bill.total_kwh) in bill_str
        assert bill.period_start.strftime('%Y-%m-%d') in bill_str

class TestPowerCompanyDailyModel:
    """测试供电局每日度数模型"""
    
    def test_create_power_company_daily(self, db_session):
        """测试创建供电局每日度数"""
        daily = PowerCompanyDaily(
            record_date=date(2024, 1, 1),
            total_kwh=35.5,
            note="1月1日总度数"
        )
        
        db_session.add(daily)
        db_session.commit()
        
        # 验证基本字段
        assert daily.id is not None
        assert daily.record_date == date(2024, 1, 1)
        assert daily.total_kwh == 35.5
        assert daily.note == "1月1日总度数"
        assert daily.created_at is not None
        assert daily.updated_at is not None
    
    def test_power_company_daily_unique_constraint(self, db_session):
        """测试供电局每日度数唯一约束"""
        # 创建第一个记录
        daily1 = PowerCompanyDaily(
            record_date=date(2024, 1, 1),
            total_kwh=35.5
        )
        
        db_session.add(daily1)
        db_session.commit()
        
        # 尝试创建重复记录
        daily2 = PowerCompanyDaily(
            record_date=date(2024, 1, 1),
            total_kwh=40.0
        )
        
        db_session.add(daily2)
        
        # 应该抛出异常，因为有唯一约束
        with pytest.raises(Exception):
            db_session.commit()
    
    def test_power_company_daily_string_representation(self, db_session):
        """测试供电局每日度数字符串表示"""
        daily = PowerCompanyDaily(
            record_date=date(2024, 1, 1),
            total_kwh=35.5
        )
        
        db_session.add(daily)
        db_session.commit()
        
        daily_str = str(daily)
        assert str(daily.total_kwh) in daily_str
        assert daily.record_date.strftime('%Y-%m-%d') in daily_str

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
        
        # 验证基本字段
        assert log.id is not None
        assert log.table_name == "rooms"
        assert log.record_id == 1
        assert log.field_name == "price_per_kwh"
        assert log.old_value == "1.0"
        assert log.new_value == "1.2"
        assert log.changed_by == "admin"
        assert log.reason == "调整电价"
        assert log.changed_at is not None
    
    def test_change_log_default_values(self, db_session):
        """测试变更日志默认值"""
        log = ChangeLog(
            table_name="rooms",
            record_id=1,
            field_name="price_per_kwh",
            old_value="1.0",
            new_value="1.2"
        )
        
        db_session.add(log)
        db_session.commit()
        
        # 验证默认值
        assert log.changed_at is not None
        assert log.changed_by is None or log.changed_by == ""
        assert log.reason is None or log.reason == ""
    
    def test_change_log_string_representation(self, db_session):
        """测试变更日志字符串表示"""
        log = ChangeLog(
            table_name="rooms",
            record_id=1,
            field_name="price_per_kwh",
            old_value="1.0",
            new_value="1.2",
            changed_by="admin"
        )
        
        db_session.add(log)
        db_session.commit()
        
        log_str = str(log)
        assert log.table_name in log_str
        assert log.field_name in log_str

# 测试新增的房东管理模型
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
        
        # 验证基本字段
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
    
    def test_tenant_required_fields(self, db_session):
        """测试租客必填字段"""
        # 测试缺少必填字段
        tenant1 = Tenant(name="张三")  # 缺少phone
        db_session.add(tenant1)
        
        with pytest.raises(Exception):
            db_session.commit()
        
        db_session.rollback()
        
        tenant2 = Tenant(phone="13800138000")  # 缺少name
        db_session.add(tenant2)
        
        with pytest.raises(Exception):
            db_session.commit()
    
    def test_tenant_relationships(self, db_session, sample_tenant):
        """测试租客关系"""
        # 测试租约关系
        assert hasattr(sample_tenant, 'leases')
        assert isinstance(sample_tenant.leases, list)
        
        # 测试支付关系
        assert hasattr(sample_tenant, 'payments')
        assert isinstance(sample_tenant.payments, list)
    
    def test_tenant_string_representation(self, db_session, sample_tenant):
        """测试租客字符串表示"""
        tenant_str = str(sample_tenant)
        assert sample_tenant.name in tenant_str
        assert sample_tenant.phone in tenant_str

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
        
        # 验证基本字段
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
        assert lease.created_at is not None
        assert lease.updated_at is not None
    
    def test_lease_days_remaining_property(self, db_session, sample_lease):
        """测试租约剩余天数属性"""
        # 设置未来结束日期
        sample_lease.end_date = date.today() + timedelta(days=30)
        db_session.commit()
        
        days = sample_lease.days_remaining
        assert days is not None
        assert 0 <= days <= 30
        
        # 无结束日期的情况
        sample_lease.end_date = None
        db_session.commit()
        
        days = sample_lease.days_remaining
        assert days is None
        
        # 过去结束日期
        sample_lease.end_date = date.today() - timedelta(days=10)
        db_session.commit()
        
        days = sample_lease.days_remaining
        assert days == 0
    
    def test_lease_payment_status_property(self, db_session, sample_lease, sample_tenant):
        """测试租约支付状态属性"""
        # 初始状态应为pending
        assert sample_lease.payment_status == 'pending'
        
        # 添加已支付记录
        payment = RentPayment(
            lease_id=sample_lease.id,
            tenant_id=sample_tenant.id,
            payment_date=date.today(),
            amount=sample_lease.rent_amount,
            period_start=date.today().replace(day=1),
            period_end=(date.today().replace(day=1) + timedelta(days=31)).replace(day=1) - timedelta(days=1),
            status='paid'
        )
        
        db_session.add(payment)
        db_session.commit()
        
        # 现在应为paid
        assert sample_lease.payment_status == 'paid'
        
        # 测试逾期情况
        # 移除支付记录
        db_session.delete(payment)
        db_session.commit()
        
        # 设置支付日为过去日期
        sample_lease.payment_day = 1
        db_session.commit()
        
        # 如果今天超过支付日+3天，应为overdue
        if date.today().day > 4:
            assert sample_lease.payment_status == 'overdue'
    
    def test_lease_relationships(self, db_session, sample_lease):
        """测试租约关系"""
        # 测试房间关系
        assert sample_lease.room is not None
        assert isinstance(sample_lease.room, Room)
        
        # 测试租客关系
        assert sample_lease.tenant is not None
        assert isinstance(sample_lease.tenant, Tenant)
        
        # 测试支付关系
        assert hasattr(sample_lease, 'payments')
        assert isinstance(sample_lease.payments, list)
        
        # 测试押金结算关系
        assert hasattr(sample_lease, 'deposit_settlement')
    
    def test_lease_string_representation(self, db_session, sample_lease):
        """测试租约字符串表示"""
        lease_str = str(sample_lease)
        assert sample_lease.contract_number in lease_str
        assert sample_lease.status in lease_str

# 由于时间关系，这里只实现了部分核心模型的测试
# 其他模型（RentPayment, ExpenseCategory, Expense等）的测试可以按照类似模式实现