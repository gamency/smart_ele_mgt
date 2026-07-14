from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()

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

    readings = db.relationship('MeterReading', backref='room', lazy=True, cascade='all, delete-orphan')
    daily_stats = db.relationship('DailyStat', backref='room', lazy=True, cascade='all, delete-orphan')
    changes = db.relationship('MeterChange', backref='room', lazy=True, cascade='all, delete-orphan')
    
    # 在 Room 模型中增加
    meter_type = db.Column(db.String(20), default='mechanical')  # mechanical / digital
    last_reading = db.Column(db.Float, nullable=True)
    last_reading_date = db.Column(db.Date, nullable=True)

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
    current_sync_log_id = db.Column(db.Integer, db.ForeignKey('smart_sync_logs.id'))
    current_sync_log = db.relationship('SmartSyncLog', foreign_keys=[current_sync_log_id])

    # room = db.relationship('Room', backref='readings')
    current_sync_log = db.relationship('SmartSyncLog', foreign_keys=[current_sync_log_id])

    # ====== 新增字段（智能抄表用） ======
    source = db.Column(db.String(20), default='manual')   # 'manual' / 'ai'
    photo_path = db.Column(db.String(200))                 # 照片存储路径
    confidence = db.Column(db.Float)                       # OCR置信度
    batch_id = db.Column(db.String(36))                    # 同步批次号
    time_label = db.Column(db.String(20))                  # 时段标签
    
    model_type = db.Column(db.String(20), default='ocr')
    input_tokens = db.Column(db.Integer)
    output_tokens = db.Column(db.Integer)
    total_tokens = db.Column(db.Integer)
    model_raw_text = db.Column(db.Text)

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

# ==================== 供电局区间总账单表（增强版）====================
class PowerCompanyBill(db.Model):
    __tablename__ = 'power_company_bills'
    id = db.Column(db.Integer, primary_key=True)
    period_start = db.Column(db.Date, nullable=False)
    period_end = db.Column(db.Date, nullable=False)
    total_kwh = db.Column(db.Float, nullable=False)
    input_date = db.Column(db.DateTime, default=datetime.now)  # 改为 DateTime 精确到秒
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    updated_by = db.Column(db.String(50), default='system')  # 操作人
    edit_count = db.Column(db.Integer, default=0)  # 修改次数
    note = db.Column(db.String(200))

# ==================== 供电局每日度数表（逐日明细）====================
class PowerCompanyDaily(db.Model):
    __tablename__ = 'power_company_daily'
    id = db.Column(db.Integer, primary_key=True)
    record_date = db.Column(db.Date, nullable=False, unique=True)
    total_kwh = db.Column(db.Float, nullable=False)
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
    model_type = db.Column(db.String(20), default='ocr')
    input_tokens = db.Column(db.Integer)
    output_tokens = db.Column(db.Integer)
    total_tokens = db.Column(db.Integer)
    model_raw_text = db.Column(db.Text)

    room = db.relationship('Room', backref='sync_logs')