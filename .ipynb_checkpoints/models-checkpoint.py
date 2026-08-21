# models.py
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()

# ========== 现有表（扩展） ==========

class Room(db.Model):
    __tablename__ = 'rooms'
    id = db.Column(db.Integer, primary_key=True)
    floor = db.Column(db.Integer, nullable=False, default=0)
    name = db.Column(db.String(50), nullable=False)
    room_type = db.Column(db.String(20), nullable=False, default='分户出租')
    price_per_kwh = db.Column(db.Float, nullable=False, default=1.0)
    initial_reading = db.Column(db.Float, nullable=False, default=0)
    initial_date = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(20), default='active')
    sort_order = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.now)
    
    # ===== 新增字段 =====
    cost_owner = db.Column(db.String(20), default='tenant')  # tenant / landlord / public
    meter_type = db.Column(db.String(20), default='mechanical')

    water_mode = db.Column(db.String(20), default='default')  

    readings = db.relationship('MeterReading', backref='room', lazy=True, cascade='all, delete-orphan')
    daily_stats = db.relationship('DailyStat', backref='room', lazy=True, cascade='all, delete-orphan')
    changes = db.relationship('MeterChange', backref='room', lazy=True, cascade='all, delete-orphan')
    # 新关系
    meters = db.relationship('Meter', backref='room', lazy=True)
    tenancy_records = db.relationship('TenancyRecord', backref='room', lazy=True)
    rent_bills = db.relationship('RentBill', backref='room', lazy=True)
    payment_records = db.relationship('PaymentRecord', backref='room', lazy=True)
    deposit_records = db.relationship('DepositRecord', backref='room', lazy=True)
    repair_expenses = db.relationship('RepairExpense', backref='room', lazy=True)

class MeterPoint(db.Model):
    __tablename__ = 'meter_points'
    id = db.Column(db.Integer, primary_key=True)
    point_name = db.Column(db.String(10), nullable=False)
    sort_order = db.Column(db.Integer, nullable=False)

class MeterReading(db.Model):
    __tablename__ = 'meter_readings'
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey('rooms.id'), nullable=False)
    reading_date = db.Column(db.Date, nullable=False)
    point_id = db.Column(db.Integer, db.ForeignKey('meter_points.id'), nullable=False)
    reading_value = db.Column(db.Float, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    updated_by = db.Column(db.String(50), default='system')
    confidence = db.Column(db.Float)
    
    # ===== 新增字段 =====
    resource_type = db.Column(db.String(20), default='electric')  # electric / cold_water / hot_water
    meter_id = db.Column(db.Integer, db.ForeignKey('meters.id'))
    photo_path = db.Column(db.String(200))
    source = db.Column(db.String(20), default='manual')
    confirmed = db.Column(db.Boolean, default=True)

    model_type = db.Column(db.String(20), default='ocr')   # ocr / llm / manual
    input_tokens = db.Column(db.Integer)
    output_tokens = db.Column(db.Integer)
    total_tokens = db.Column(db.Integer)
    model_raw_text = db.Column(db.Text)
    batch_id = db.Column(db.String(36))           # 批次ID（智能抄表批次）
    time_label = db.Column(db.String(20))         # 时段标签（如 morning/evening）
    source = db.Column(db.String(20), default='manual')  # 来源（manual/ai/llm/copy）
    confirmed = db.Column(db.Boolean, default=True)      # 是否确认

    # 关系
    meter = db.relationship('Meter', backref='readings')
    current_sync_log_id = db.Column(db.Integer, db.ForeignKey('smart_sync_logs.id'))


class DailyStat(db.Model):
    __tablename__ = 'daily_stats'
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey('rooms.id'), nullable=False)
    stat_date = db.Column(db.Date, nullable=False)
    exact_kwh = db.Column(db.Float, default=0)
    estimated_kwh = db.Column(db.Float, default=0)
    total_kwh = db.Column(db.Float, default=0)
    total_cost = db.Column(db.Float, default=0)
    cumulative_kwh = db.Column(db.Float, default=0)
    status = db.Column(db.String(20), default='missing')
    estimation_note = db.Column(db.String(200), default='')
    # ===== 新增字段 =====
    resource_type = db.Column(db.String(20), default='electric')

    __table_args__ = (db.UniqueConstraint('room_id', 'stat_date', name='uix_room_date'),)

class MeterChange(db.Model):
    __tablename__ = 'meter_changes'
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey('rooms.id'), nullable=False)
    old_final_reading = db.Column(db.Float, nullable=False)
    new_initial_reading = db.Column(db.Float, nullable=False)
    change_date = db.Column(db.Date, nullable=False)
    reason = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.now)

class PowerCompanyBill(db.Model):
    __tablename__ = 'power_company_bills'
    id = db.Column(db.Integer, primary_key=True)
    period_start = db.Column(db.Date, nullable=False)
    period_end = db.Column(db.Date, nullable=False)
    total_kwh = db.Column(db.Float, nullable=False)
    total_amount = db.Column(db.Float, default=0.0)   # 新增
    input_date = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    updated_by = db.Column(db.String(50), default='system')
    edit_count = db.Column(db.Integer, default=0)
    note = db.Column(db.String(200))

class PowerCompanyDaily(db.Model):
    __tablename__ = 'power_company_daily'
    id = db.Column(db.Integer, primary_key=True)
    record_date = db.Column(db.Date, nullable=False, unique=True)
    total_kwh = db.Column(db.Float, nullable=False)
    total_amount = db.Column(db.Float, default=0.0)           # 新增：总金额（元）
    input_source = db.Column(db.String(20), default='manual')
    note = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

class ChangeLog(db.Model):
    __tablename__ = 'change_logs'
    id = db.Column(db.Integer, primary_key=True)
    table_name = db.Column(db.String(50))
    record_id = db.Column(db.Integer)
    field_name = db.Column(db.String(50))
    old_value = db.Column(db.String(100))
    new_value = db.Column(db.String(100))
    changed_by = db.Column(db.String(50))
    changed_at = db.Column(db.DateTime, default=datetime.now)
    reason = db.Column(db.String(200))


# ========== 新增表 ==========

class ResourceType(db.Model):
    __tablename__ = 'resource_types'
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)  # electric / cold_water / hot_water
    name = db.Column(db.String(50), nullable=False)
    unit = db.Column(db.String(10))  # 度 / 吨
    default_price = db.Column(db.Float)
    sort_order = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.now)

class Meter(db.Model):
    __tablename__ = 'meters'
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey('rooms.id'), nullable=False)
    resource_type = db.Column(db.String(20), nullable=False)  # electric / cold_water / hot_water
    meter_number = db.Column(db.String(50))
    initial_reading = db.Column(db.Float, default=0)
    current_reading = db.Column(db.Float)
    current_reading_date = db.Column(db.Date)
    unit_price = db.Column(db.Float)  # 可覆盖默认单价
    status = db.Column(db.String(20), default='active')  # active / inactive / replaced
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

class MeterReplacement(db.Model):
    __tablename__ = 'meter_replacements'
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey('rooms.id'), nullable=False)
    old_meter_id = db.Column(db.Integer, db.ForeignKey('meters.id'), nullable=False)
    new_meter_id = db.Column(db.Integer, db.ForeignKey('meters.id'), nullable=False)
    old_final_reading = db.Column(db.Float)
    new_initial_reading = db.Column(db.Float)
    replacement_date = db.Column(db.Date, nullable=False)
    reason = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.now)

class ExternalBill(db.Model):
    __tablename__ = 'external_bills'
    id = db.Column(db.Integer, primary_key=True)
    resource_type = db.Column(db.String(20), nullable=False)  # electric / cold_water / hot_water
    period_start = db.Column(db.Date, nullable=False)
    period_end = db.Column(db.Date, nullable=False)
    total_usage = db.Column(db.Float)
    total_amount = db.Column(db.Float)
    bill_date = db.Column(db.Date)
    note = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

# models.py - TenancyRecord 类

class TenancyRecord(db.Model):
    __tablename__ = 'tenancy_records'
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey('rooms.id'), nullable=False)
    tenant_name = db.Column(db.String(100))
    tenant_phone = db.Column(db.String(20))
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date)
    monthly_rent = db.Column(db.Float, nullable=False)
    deposit = db.Column(db.Float)
    billing_mode = db.Column(db.String(20), default='monthly')
    status = db.Column(db.String(20), default='active')
    note = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    
    # ===== 新增字段 =====
    collection_day = db.Column(db.Integer, default=1)      # 约定交租日（1-31）
    deposit_held = db.Column(db.Float, default=0)          # 押金金额（冗余字段）

    # 关联
    payments = db.relationship('PaymentRecord', backref='tenancy', lazy=True)
    rent_bills = db.relationship('RentBill', backref='tenancy', lazy=True)
    deposits = db.relationship('DepositRecord', backref='tenancy', lazy=True)

        # ===== 新增：租约交接抄表字段 =====
    # 起始抄表读数（签约时）
    initial_electric = db.Column(db.Float, default=0)       # 起始电表读数
    initial_cold_water = db.Column(db.Float, default=0)     # 起始冷水表读数
    initial_hot_water = db.Column(db.Float, default=0)      # 起始热水表读数
    
    # 终止抄表读数（退租时）
    final_electric = db.Column(db.Float)                    # 终止电表读数
    final_cold_water = db.Column(db.Float)                  # 终止冷水表读数
    final_hot_water = db.Column(db.Float)                   # 终止热水表读数

class RentBill(db.Model):
    __tablename__ = 'rent_bills'
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey('rooms.id'), nullable=False)
    tenancy_id = db.Column(db.Integer, db.ForeignKey('tenancy_records.id'))
    bill_month = db.Column(db.String(7), nullable=False)  # 2026-07
    period_start = db.Column(db.Date, nullable=False)
    period_end = db.Column(db.Date, nullable=False)
    rent_amount = db.Column(db.Float, default=0)
    electricity_amount = db.Column(db.Float, default=0)
    cold_water_amount = db.Column(db.Float, default=0)
    hot_water_amount = db.Column(db.Float, default=0)
    public_share_amount = db.Column(db.Float, default=0)
    other_amount = db.Column(db.Float, default=0)
    total_amount = db.Column(db.Float, default=0)
    status = db.Column(db.String(20), default='pending')  # pending / partial / paid / waived
    generated_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    rent_note = db.Column(db.String(100), default='')  # 房租备注，如"预收 7/7~8/6"


class PaymentRecord(db.Model):
    __tablename__ = 'payment_records'
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey('rooms.id'), nullable=False)
    bill_id = db.Column(db.Integer, db.ForeignKey('rent_bills.id'))
    tenancy_id = db.Column(db.Integer, db.ForeignKey('tenancy_records.id'))
    amount = db.Column(db.Float, nullable=False)
    payment_date = db.Column(db.Date)
    payment_method = db.Column(db.String(20))  # cash / wechat / alipay / bank
    note = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.now)

class DepositRecord(db.Model):
    __tablename__ = 'deposit_records'
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey('rooms.id'), nullable=False)
    tenancy_id = db.Column(db.Integer, db.ForeignKey('tenancy_records.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False)  # 押金金额
    received_date = db.Column(db.Date, nullable=False)  # 收取日期
    refund_date = db.Column(db.Date)  # 退还日期
    refund_amount = db.Column(db.Float)  # 实际退还金额
    deduction_note = db.Column(db.String(200))  # 扣除说明（如：欠费¥50、清洁费¥100）
    status = db.Column(db.String(20), default='active')  # active / refunded / partial_refund
    note = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)


class PublicExpense(db.Model):
    __tablename__ = 'public_expenses'
    id = db.Column(db.Integer, primary_key=True)
    expense_type = db.Column(db.String(30), nullable=False)  # elevator_maintenance / network / public_water / public_electric / other
    amount = db.Column(db.Float, nullable=False)
    expense_date = db.Column(db.Date, nullable=False)
    note = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    is_shareable = db.Column(db.Boolean, default=False)  # 是否参与分摊


class RepairExpense(db.Model):
    __tablename__ = 'repair_expenses'
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey('rooms.id'))
    tenant_name = db.Column(db.String(100))
    repair_item = db.Column(db.String(100), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    cost_owner = db.Column(db.String(20), default='landlord')  # landlord / tenant
    repair_date = db.Column(db.Date, nullable=False)
    repair_person = db.Column(db.String(100))
    note = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

class ModelVersion(db.Model):
    __tablename__ = 'model_versions'
    id = db.Column(db.Integer, primary_key=True)
    model_type = db.Column(db.String(20), nullable=False)  # ocr / llm / local_yolo
    version = db.Column(db.String(20), nullable=False)
    description = db.Column(db.String(200))
    is_current = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.now)

class TrainingDataset(db.Model):
    __tablename__ = 'training_dataset'
    id = db.Column(db.Integer, primary_key=True)
    reading_id = db.Column(db.Integer, db.ForeignKey('meter_readings.id'))
    room_id = db.Column(db.Integer, db.ForeignKey('rooms.id'))
    resource_type = db.Column(db.String(20))
    image_path = db.Column(db.String(200))
    label_reading = db.Column(db.Float)
    is_correct = db.Column(db.Boolean)
    is_used_for_training = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.now)

# 新建 SmartReading 模型
class SmartReading(db.Model):
    __tablename__ = 'smart_readings'
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey('rooms.id'), nullable=False)
    reading = db.Column(db.Float, nullable=False)          # 最终确认的读数
    read_date = db.Column(db.Date, nullable=False)
    read_time = db.Column(db.String(10))                  # HH:MM
    time_label = db.Column(db.String(20))                 # 'morning' / 'evening'
    source = db.Column(db.String(20), default='ai')      # 'ai' / 'manual'
    photo_path = db.Column(db.String(200))               # 服务器端存储路径
    confidence = db.Column(db.Float)                     # OCR置信度
    batch_id = db.Column(db.String(36))                  # 同步批次UUID
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    confirmed = db.Column(db.Boolean, default=True)      # 是否已复核确认

    room = db.relationship('Room', backref='smart_readings')

# models.py 中新增

class SystemConfig(db.Model):
    __tablename__ = 'system_config'
    id = db.Column(db.Integer, primary_key=True)
    config_key = db.Column(db.String(50), unique=True, nullable=False)
    config_value = db.Column(db.String(200))
    description = db.Column(db.String(200))
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

class SmartSyncLog(db.Model):
    __tablename__ = 'smart_sync_logs'
    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(db.String(36), nullable=False)
    local_id = db.Column(db.String(50), nullable=False)
    room_id = db.Column(db.Integer, db.ForeignKey('rooms.id'), nullable=False)
    read_date = db.Column(db.Date, nullable=False)
    point_id = db.Column(db.Integer)
    time_label = db.Column(db.String(20))
    photo_path = db.Column(db.String(200))
    source = db.Column(db.String(20), default='ai')
    status = db.Column(db.String(20), nullable=False)  # 'pending', 'processing', 'success', 'error', 'manual'
    reading_value = db.Column(db.Float)
    error_msg = db.Column(db.String(500))
    raw_text = db.Column(db.String(200))
    confidence = db.Column(db.Float)
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    model_type = db.Column(db.String(20), default='ocr')
    input_tokens = db.Column(db.Integer)
    output_tokens = db.Column(db.Integer)
    total_tokens = db.Column(db.Integer)
    model_raw_text = db.Column(db.Text)
    resource_type = db.Column(db.String(20), default='electric')  # 新增

    room = db.relationship('Room', backref='sync_logs')

# models.py - 在文件末尾添加

# ========== 智能助手会话表 ==========
class ChatSession(db.Model):
    __tablename__ = 'chat_sessions'
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), default='新对话')
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    user_id = db.Column(db.String(50), default='default')  # 后续扩展多用户
    
    messages = db.relationship('ChatMessage', backref='session', lazy=True, cascade='all, delete-orphan')


# models.py - ChatMessage 类增加字段

class ChatMessage(db.Model):
    __tablename__ = 'chat_messages'
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey('chat_sessions.id'), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.now)
    # ===== 新增：存储思考步骤（JSON 字符串） =====
    steps = db.Column(db.Text, nullable=True)  # 存储 JSON 数组
