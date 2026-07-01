#!/usr/bin/env python3
"""
房东收支管理系统 - 数据模型扩展
扩展现有models.py，添加租约、租客、费用等新模型
"""

import os
import sys

# 备份原有models.py
models_path = '/mnt/ai-storage/eletric_statistics/models.py'
backup_path = '/mnt/ai-storage/eletric_statistics/models.py.backup'

if os.path.exists(models_path):
    with open(models_path, 'r') as f:
        original_content = f.read()
    
    # 备份原文件
    with open(backup_path, 'w') as f:
        f.write(original_content)
    
    print(f"✅ 已备份原models.py到: {backup_path}")
else:
    print("❌ models.py文件不存在")
    sys.exit(1)

# 新的models.py内容
new_models_content = '''from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
from decimal import Decimal

db = SQLAlchemy()

# ==================== 原有模型 ====================

class Room(db.Model):
    """房间信息表"""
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
    
    # 新增字段 - 房东管理相关
    monthly_rent = db.Column(db.Float, default=0)  # 标准月租金
    deposit_standard = db.Column(db.Float, default=0)  # 标准押金
    area = db.Column(db.Float, default=0)  # 面积(平方米)
    configuration_notes = db.Column(db.Text)  # 配置说明
    photos = db.Column(db.Text)  # 房间照片路径，JSON格式存储
    
    # 原有关系
    readings = db.relationship('MeterReading', backref='room', lazy=True, cascade='all, delete-orphan')
    daily_stats = db.relationship('DailyStat', backref='room', lazy=True, cascade='all, delete-orphan')
    changes = db.relationship('MeterChange', backref='room', lazy=True, cascade='all, delete-orphan')
    
    # 新增关系
    leases = db.relationship('Lease', backref='room', lazy=True, cascade='all, delete-orphan')
    configurations = db.relationship('RoomConfiguration', backref='room', lazy=True, cascade='all, delete-orphan')
    expenses = db.relationship('Expense', backref='room', lazy=True, cascade='all, delete-orphan')
    
    @property
    def current_lease(self):
        """获取当前活跃的租约"""
        from sqlalchemy import and_
        return Lease.query.filter(
            and_(
                Lease.room_id == self.id,
                Lease.status == 'active',
                Lease.end_date >= datetime.now().date()
            )
        ).first()
    
    @property
    def is_occupied(self):
        """房间是否已出租"""
        return self.current_lease is not None
    
    @property
    def occupancy_status(self):
        """出租状态显示"""
        if self.is_occupied:
            return '已出租'
        return '空置中'

class MeterPoint(db.Model):
    """抄表点位表"""
    __tablename__ = 'meter_points'
    id = db.Column(db.Integer, primary_key=True)
    point_name = db.Column(db.String(10), nullable=False)
    sort_order = db.Column(db.Integer, nullable=False)

class MeterReading(db.Model):
    """电表读数表"""
    __tablename__ = 'meter_readings'
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey('rooms.id'), nullable=False)
    reading_date = db.Column(db.Date, nullable=False)
    point_id = db.Column(db.Integer, db.ForeignKey('meter_points.id'), nullable=False)
    reading_value = db.Column(db.Float, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    updated_by = db.Column(db.String(50), default='system')

class DailyStat(db.Model):
    """每日统计表"""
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
    """电表更换记录表"""
    __tablename__ = 'meter_changes'
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey('rooms.id'), nullable=False)
    old_final_reading = db.Column(db.Float, nullable=False)
    new_initial_reading = db.Column(db.Float, nullable=False)
    change_date = db.Column(db.Date, nullable=False)
    reason = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.now)

class PowerCompanyBill(db.Model):
    """供电局账单表"""
    __tablename__ = 'power_company_bills'
    id = db.Column(db.Integer, primary_key=True)
    period_start = db.Column(db.Date, nullable=False)
    period_end = db.Column(db.Date, nullable=False)
    total_kwh = db.Column(db.Float, nullable=False)
    input_date = db.Column(db.Date, default=datetime.now)
    note = db.Column(db.String(200))

class ChangeLog(db.Model):
    """变更日志表"""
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

class PowerCompanyDaily(db.Model):
    """供电局每日度数表"""
    __tablename__ = 'power_company_daily'
    id = db.Column(db.Integer, primary_key=True)
    record_date = db.Column(db.Date, nullable=False, index=True, unique=True)
    total_kwh = db.Column(db.Float, nullable=False)
    note = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

# ==================== 新增模型 - 房东管理 ====================

class Tenant(db.Model):
    """租客信息表"""
    __tablename__ = 'tenants'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    id_number = db.Column(db.String(30))  # 身份证号
    wechat = db.Column(db.String(50))  # 微信号
    emergency_contact = db.Column(db.String(100))  # 紧急联系人
    emergency_phone = db.Column(db.String(20))  # 紧急联系电话
    address = db.Column(db.String(200))  # 户籍地址
    work_unit = db.Column(db.String(100))  # 工作单位
    notes = db.Column(db.Text)  # 备注信息
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    
    # 关系
    leases = db.relationship('Lease', backref='tenant', lazy=True, cascade='all, delete-orphan')
    payments = db.relationship('RentPayment', backref='tenant', lazy=True)
    
    def __repr__(self):
        return f'<Tenant {self.name} ({self.phone})>'

class Lease(db.Model):
    """租约表"""
    __tablename__ = 'leases'
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey('rooms.id'), nullable=False)
    tenant_id = db.Column(db.Integer, db.ForeignKey('tenants.id'), nullable=False)
    
    # 租约信息
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date)
    contract_number = db.Column(db.String(50), unique=True)  # 合同编号
    contract_file = db.Column(db.String(200))  # 合同文件路径
    
    # 费用信息
    rent_amount = db.Column(db.Float, nullable=False)  # 月租金
    deposit_amount = db.Column(db.Float, nullable=False)  # 押金
    management_fee = db.Column(db.Float, default=0)  # 管理费/月
    water_price = db.Column(db.Float, default=0)  # 水费单价
    electricity_price = db.Column(db.Float, default=0)  # 电费单价(覆盖房间默认单价)
    
    # 状态信息
    status = db.Column(db.String(20), default='active')  # active/terminated/completed
    payment_day = db.Column(db.Integer, default=1)  # 每月支付日
    late_fee_rate = db.Column(db.Float, default=0.05)  # 滞纳金费率(每日)
    
    # 其他信息
    notes = db.Column(db.Text)  # 备注
    created_by = db.Column(db.String(50), default='system')
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    
    # 关系
    payments = db.relationship('RentPayment', backref='lease', lazy=True, cascade='all, delete-orphan')
    deposit_settlement = db.relationship('DepositSettlement', backref='lease', lazy=True, uselist=False, cascade='all, delete-orphan')
    
    # 索引
    __table_args__ = (
        db.Index('idx_lease_status', 'status'),
        db.Index('idx_lease_dates', 'start_date', 'end_date'),
    )
    
    @property
    def days_remaining(self):
        """剩余天数"""
        if not self.end_date:
            return None
        from datetime import date
        remaining = (self.end_date - date.today()).days
        return max(0, remaining) if remaining else 0
    
    @property
    def payment_status(self):
        """支付状态"""
        from datetime import date
        today = date.today()
        
        # 检查本月租金是否已支付
        current_month = today.replace(day=1)
        paid = RentPayment.query.filter(
            RentPayment.lease_id == self.id,
            RentPayment.period_start == current_month,
            RentPayment.status == 'paid'
        ).first()
        
        if paid:
            return 'paid'
        
        # 检查是否逾期
        if today.day > self.payment_day + 3:  # 允许3天宽限期
            return 'overdue'
        
        return 'pending'
    
    def __repr__(self):
        return f'<Lease {self.contract_number} ({self.status})>'

class RentPayment(db.Model):
    """租金支付记录表"""
    __tablename__ = 'rent_payments'
    id = db.Column(db.Integer, primary_key=True)
    lease_id = db.Column(db.Integer, db.ForeignKey('leases.id'), nullable=False)
    tenant_id = db.Column(db.Integer, db.ForeignKey('tenants.id'), nullable=False)
    
    # 支付信息
    payment_date = db.Column(db.Date, nullable=False)
    amount = db.Column(db.Float, nullable=False)
    period_start = db.Column(db.Date, nullable=False)  # 租金覆盖开始日期
    period_end = db.Column(db.Date, nullable=False)    # 租金覆盖结束日期
    
    # 支付详情
    payment_method = db.Column(db.String(20))  # cash/bank/wechat/alipay
    transaction_id = db.Column(db.String(100))  # 交易流水号
    bank_account = db.Column(db.String(100))  # 银行账户信息
    payer_name = db.Column(db.String(100))  # 付款人姓名
    
    # 状态信息
    status = db.Column(db.String(20), default='paid')  # paid/overdue/waived/refunded
    late_fee = db.Column(db.Float, default=0)  # 滞纳金
    discount = db.Column(db.Float, default=0)  # 折扣
    
    # 其他信息
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    
    # 索引
    __table_args__ = (
        db.Index('idx_payment_date', 'payment_date'),
        db.Index('idx_payment_status', 'status'),
    )
    
    @property
    def net_amount(self):
        """净支付金额 = 金额 + 滞纳金 - 折扣"""
        return self.amount + self.late_fee - self.discount
    
    def __repr__(self):
        return f'<RentPayment {self.id} ¥{self.amount} ({self.status})>'

class ExpenseCategory(db.Model):
    """费用分类表"""
    __tablename__ = 'expense_categories'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    type = db.Column(db.String(20))  # fixed/variable/public/maintenance/other
    description = db.Column(db.Text)
    sort_order = db.Column(db.Integer, default=0)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.now)
    
    # 关系
    expenses = db.relationship('Expense', backref='category', lazy=True)
    
    def __repr__(self):
        return f'<ExpenseCategory {self.name} ({self.type})>'

class Expense(db.Model):
    """支出记录表"""
    __tablename__ = 'expenses'
    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey('expense_categories.id'), nullable=False)
    room_id = db.Column(db.Integer, db.ForeignKey('rooms.id'))  # 可为空，表示公共支出
    
    # 支出信息
    amount = db.Column(db.Float, nullable=False)
    expense_date = db.Column(db.Date, nullable=False)
    description = db.Column(db.Text)
    
    # 支付信息
    payment_method = db.Column(db.String(20))  # cash/bank/wechat/alipay
    invoice_number = db.Column(db.String(50))  # 发票号
    vendor = db.Column(db.String(100))  # 供应商/收款方
    vendor_contact = db.Column(db.String(100))  # 供应商联系方式
    
    # 状态信息
    status = db.Column(db.String(20), default='paid')  # paid/pending/cancelled
    receipt_file = db.Column(db.String(200))  # 收据/发票文件路径
    
    # 其他信息
    notes = db.Column(db.Text)
    created_by = db.Column(db.String(50), default='system')
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    
    # 索引
    __table_args__ = (
        db.Index('idx_expense_date', 'expense_date'),
        db.Index('idx_expense_status', 'status'),
    )
    
    @property
    def is_public(self):
        """是否为公共支出"""
        return self.room_id is None
    
    def __repr__(self):
        room_info = f"房间{self.room_id}" if self.room_id else "公共"
        return f'<Expense {room_info} ¥{self.amount} ({self.expense_date})>'

class RoomConfiguration(db.Model):
    """房间配置表"""
    __tablename__ = 'room_configurations'
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey('rooms.id'), nullable=False)
    
    # 配置信息
    item_name = db.Column(db.String(100), nullable=False)  # 如: 空调、热水器、床
    item_type = db.Column(db.String(50))  # furniture/appliance/fixture/other
    brand = db.Column(db.String(50))
    model = db.Column(db.String(50))
    serial_number = db.Column(db.String(100))  # 序列号
    
    # 状态信息
    status = db.Column(db.String(20), default='正常')  # 正常/维修中/已损坏/已更换
    purchase_date = db.Column(db.Date)
    purchase_price = db.Column(db.Float)
    warranty_period = db.Column(db.Integer)  # 保修期(月)
    
    # 其他信息
    photos = db.Column(db.Text)  # 照片路径，JSON格式
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    
    # 关系
    maintenance_records = db.relationship('MaintenanceRecord', backref='configuration', lazy=True, cascade='all, delete-orphan')
    
    def __repr__(self):
        return f'<RoomConfiguration {self.item_name} ({self.status})>'

class MaintenanceRecord(db.Model):
    """维护记录表"""
    __tablename__ = 'maintenance_records'
    id = db.Column(db.Integer, primary_key=True)
    configuration_id = db.Column(db.Integer, db.ForeignKey('room_configurations.id'), nullable=False)
    room_id = db.Column(db.Integer, db.ForeignKey('rooms.id'), nullable=False)
    
    # 维护信息
    maintenance_date = db.Column(db.Date, nullable=False)
    maintenance_type = db.Column(db.String(50))  # 清洗/维修/更换/检查
    description = db.Column(db.Text)
    cost = db.Column(db.Float, default=0)
    
    # 执行信息
    performed_by = db.Column(db.String(100))  # 执行人/公司
    contact_info = db.Column(db.String(100))  # 联系方式
    invoice_number = db.Column(db.String(50))  # 发票号
    
    # 状态信息
    status = db.Column(db.String(20), default='completed')  # planned/in_progress/completed
    next_maintenance_date = db.Column(db.Date)  # 下次维护日期
    
    # 其他信息
    photos = db.Column(db.Text)  # 维护前后照片
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.now)
    
    def __repr__(self):
        return f'<MaintenanceRecord {self.maintenance_type} ({self.status})>'

class DepositSettlement(db.Model):
    """押金结算表"""
    __tablename__ = 'deposit_settlements'
    id = db.Column(db.Integer, primary_key=True)
    lease_id = db.Column(db.Integer, db.ForeignKey('leases.id'), nullable=False)
    
    # 结算信息
    settlement_date = db.Column(db.Date, nullable=False)
    original_deposit = db.Column(db.Float, nullable=False)  # 原始押金
    total_deductions = db.Column(db.Float, default=0)  # 总扣除金额
    refund_amount = db.Column(db.Float, nullable=False)  # 实际退还金额
    
    # 结算详情
    check_out_date = db.Column(db.Date)  # 退房日期
    check_out_inspector = db.Column(db.String(100))  # 退房检查人
    settlement_method = db.Column(db.String(20))  # cash/bank/wechat/alipay
    transaction_id = db.Column(db.String(100))  # 退款交易流水号
    
    # 状态信息
    status = db.Column(db.String(20), default='completed')  # pending/completed/cancelled
    tenant_confirmed = db.Column(db.Boolean, default=False)  # 租客确认
    landlord_confirmed = db.Column(db.Boolean, default=False)  # 房东确认
    
    # 其他信息
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    
    # 关系
    deduction_items = db.relationship('DepositDeduction', backref='settlement', lazy=True, cascade='all, delete-orphan')
    
    @property
    def deduction_details(self):
        """扣除明细汇总"""
        return {
            'unpaid_rent': sum(d.amount for d in self.deduction_items if d.deduction_type == 'unpaid_rent'),
            'unpaid_utilities': sum(d.amount for d in self.deduction_items if d.deduction_type == 'unpaid_utilities'),
            'damage_repair': sum(d.amount for d in self.deduction_items if d.deduction_type == 'damage_repair'),
            'cleaning_fee': sum(d.amount for d in self.deduction_items if d.deduction_type == 'cleaning_fee'),
            'other': sum(d.amount for d in self.deduction_items if d.deduction_type == 'other'),
        }
    
    def __repr__(self):
        return f'<DepositSettlement 押金¥{self.original_deposit} 退款¥{self.refund_amount}>'

class DepositDeduction(db.Model):
    """押金扣除明细表"""
    __tablename__ = 'deposit_deductions'
    id = db.Column(db.Integer, primary_key=True)
    settlement_id = db.Column(db.Integer, db.ForeignKey('deposit_settlements.id'), nullable=False)
    
    # 扣除信息
    deduction_type = db.Column(db.String(50))  # unpaid_rent/unpaid_utilities/damage_repair/cleaning_fee/other
    amount = db.Column(db.Float, nullable=False)
    description = db.Column(db.Text)
    
    # 证据信息
    evidence_type = db.Column(db.String(20))  # photo/invoice/receipt/other
    evidence_file = db.Column(db.String(200))  # 证据文件路径
    evidence_notes = db.Column(db.Text)  # 证据说明
    
    # 其他信息
    created_at = db.Column(db.DateTime, default=datetime.now)
    
    def __repr__(self):
        return f'<DepositDeduction {self.deduction_type} ¥{self.amount}>'

class UtilityBill(db.Model):
    """水电费账单表（扩展）"""
    __tablename__ = 'utility_bills'
    id = db.Column(db.Integer, primary_key=True)
    lease_id = db.Column(db.Integer, db.ForeignKey('leases.id'), nullable=False)
    room_id = db.Column(db.Integer, db.ForeignKey('rooms.id'), nullable=False)
    
    # 账单信息
    bill_date = db.Column(db.Date, nullable=False)  # 账单月份
    electricity_usage = db.Column(db.Float, default=0)  # 用电量(度)
    electricity_cost = db.Column(db.Float, default=0)  # 电费
    water_usage = db.Column(db.Float, default=0)  # 用水量(吨)
    water_cost = db.Column(db.Float, default=0)  # 水费
    other_utilities = db.Column(db.Float, default=0)  # 其他费用
    
    # 状态信息
    total_amount = db.Column(db.Float, nullable=False)  # 总金额
    status = db.Column(db.String(20), default='unpaid')  # unpaid/paid/waived
    payment_date = db.Column(db.Date)  # 支付日期
    
    # 其他信息
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    
    def __repr__(self):
        return f'<UtilityBill {self.bill_date} ¥{self.total_amount} ({self.status})>'

class Notification(db.Model):
    """通知提醒表"""
    __tablename__ = 'notifications'
    id = db.Column(db.Integer, primary_key=True)
    
    # 通知信息
    notification_type = db.Column(db.String(50))  # rent_due/rent_overdue/lease_expiring/maintenance_due
    title = db.Column(db.String(200), nullable=False)
    message = db.Column(db.Text)
    
    # 关联信息
    related_type = db.Column(db.String(50))  # lease/payment/expense/maintenance
    related_id = db.Column(db.Integer)
    
    # 状态信息
    status = db.Column(db.String(20), default='unread')  # unread/read/archived
    priority = db.Column(db.String(20), default='normal')  # low/normal/high/urgent
    
    # 时间信息
    due_date = db.Column(db.Date)  # 到期日期
    sent_date = db.Column(db.DateTime)  # 发送时间
    read_date = db.Column(db.DateTime)  # 阅读时间
    
    # 其他信息
    created_at = db.Column(db.DateTime, default=datetime.now)
    
    def __repr__(self):
        return f'<Notification {self.notification_type}: {self.title}>'

# ==================== 初始化数据 ====================

def init_landlord_data():
    """初始化房东管理相关的基础数据"""
    from datetime import date
    
    # 初始化费用分类
    expense_categories = [
        # 固定费用
        {'name': '物业费', 'type': 'fixed', 'sort_order': 1},
        {'name': '网络费', 'type': 'fixed', 'sort_order': 2},
        {'name': '有线电视费', 'type': 'fixed', 'sort_order': 3},
        {'name': '保险费', 'type': 'fixed', 'sort_order': 4},
        
        # 公共费用
        {'name': '公共电费', 'type': 'public', 'sort_order': 10},
        {'name': '公共水费', 'type': 'public', 'sort_order': 11},
        {'name': '电梯电费', 'type': 'public', 'sort_order': 12},
        {'name': '走廊照明', 'type': 'public', 'sort_order': 13},
        {'name': '监控电费', 'type': 'public', 'sort_order': 14},
        
        # 维护费用
        {'name': '空调清洗', 'type': 'maintenance', 'sort_order': 20},
        {'name': '电器维修', 'type': 'maintenance', 'sort_order': 21},
        {'name': '房屋修缮', 'type': 'maintenance', 'sort_order': 22},
        {'name': '管道疏通', 'type': 'maintenance', 'sort_order': 23},
        {'name': '墙面刷新', 'type': 'maintenance', 'sort_order': 24},
        
        # 其他费用
        {'name': '清洁服务', 'type': 'other', 'sort_order': 30},
        {'name': '垃圾清运', 'type': 'other', 'sort_order': 31},
        {'name': '办公用品', 'type': 'other', 'sort_order': 32},
        {'name': '交通费用', 'type': 'other', 'sort_order': 33},
        {'name': '其他杂费', 'type': 'other', 'sort_order': 99},
    ]
    
    for cat_data in expense_categories:
        category = ExpenseCategory.query.filter_by(name=cat_data['name']).first()
        if not category:
            category = ExpenseCategory(**cat_data)
            db.session.add(category)
    
    db.session.commit()
    print("✅ 费用分类数据初始化完成")
'''

# 写入新的models.py
with open(models_path, 'w') as f:
    f.write(new_models_content)

print("✅ 新的models.py已写入")
print("📊 新增模型统计:")
print("  - Tenant: 租客信息表")
print("  - Lease: 租约表")
print("  - RentPayment: 租金支付记录表")
print("  - ExpenseCategory: 费用分类表")
print("  - Expense: 支出记录表")
print("  - RoomConfiguration: 房间配置表")
print("  - MaintenanceRecord: 维护记录表")
print("  - DepositSettlement: 押金结算表")
print("  - DepositDeduction: 押金扣除明细表")
print("  - UtilityBill: 水电费账单表")
print("  - Notification: 通知提醒表")
print("\n⚠️ 注意: 需要运行数据库迁移命令:")
print("  flask db migrate -m 'add landlord management tables'")
print("  flask db upgrade")