"""
测试配置文件 - conftest.py
提供测试夹具和配置
"""
import pytest
import tempfile
import os
from datetime import date, datetime, timedelta
from flask import Flask
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# 临时数据库文件
TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix='.db', delete=False).name

@pytest.fixture(scope='session')
def app():
    """创建测试Flask应用"""
    from app import create_app
    
    # 创建应用实例
    app = create_app()
    
    # 更新配置为测试环境
    app.config.update({
        'TESTING': True,
        'SQLALCHEMY_DATABASE_URI': f'sqlite:///{TEST_DB_FILE}',
        'SQLALCHEMY_TRACK_MODIFICATIONS': False,
        'WTF_CSRF_ENABLED': False,  # 禁用CSRF用于测试
        'SECRET_KEY': 'test-secret-key'
    })
    
    return app

@pytest.fixture(scope='session')
def db(app):
    """创建测试数据库"""
    from models import db
    
    with app.app_context():
        # 创建所有表
        db.create_all()
        
        # 初始化抄表点数据
        from app import init_meter_points
        init_meter_points()
        
        yield db
        
        # 清理
        db.session.remove()
        db.drop_all()
    
    # 删除临时数据库文件
    if os.path.exists(TEST_DB_FILE):
        os.unlink(TEST_DB_FILE)

@pytest.fixture
def client(app):
    """创建测试客户端"""
    return app.test_client()

@pytest.fixture
def db_session(db, app):
    """创建数据库会话"""
    with app.app_context():
        # 开始一个事务
        connection = db.engine.connect()
        transaction = connection.begin()
        
        # 绑定会话
        session = db.session
        
        yield session
        
        # 回滚事务，保持数据库干净
        session.close()
        transaction.rollback()
        connection.close()

@pytest.fixture
def sample_room(db_session):
    """创建测试房间"""
    from models import Room
    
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
    from models import MeterPoint
    return MeterPoint.query.filter_by(point_name='00:00').first()

@pytest.fixture
def sample_reading(db_session, sample_room, sample_meter_point):
    """创建测试抄表读数"""
    from models import MeterReading
    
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
    from models import Room
    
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
    from models import MeterReading
    
    # 创建3天，每天7个点的读数
    for day in range(1, 4):  # 3天的数据
        for point_id in range(1, 8):  # 7个点
            reading = MeterReading(
                room_id=sample_room.id,
                reading_date=date(2024, 1, day),
                point_id=point_id,
                reading_value=100 + day * 10 + point_id,  # 递增的值
                updated_by="test_user"
            )
            db_session.add(reading)
    
    db_session.commit()
    return sample_room

@pytest.fixture
def sample_tenant(db_session):
    """创建测试租客"""
    from models import Tenant
    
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
    from models import Lease
    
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
    from models import RentPayment
    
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
    from models import ExpenseCategory
    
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
    from models import Expense
    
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