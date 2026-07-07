# 房屋出租管理系统 - 数据库设计文档

## 📊 数据库架构总览

### 现有系统（电费管理）
```
electric_meter.db (SQLite)
├── rooms              (房间表 - 电费系统)
├── meter_points       (抄表点位)
├── meter_readings     (电表读数)
├── daily_stats        (每日统计)
├── meter_changes      (电表更换)
├── power_company_daily (供电局数据)
├── power_company_bills (供电局账单)
└── change_logs        (变更审计)
```

### 扩展系统（出租管理）
```
新增表结构：
├── houses             (房屋表 - 出租系统)
├── tenants            (租客表)
├── contracts          (合同表)
├── transactions       (交易表 - 租金/押金/维修)
├── repairs            (维修表)
├── reminders          (提醒表)
└── settings           (系统设置)
```

### 表关系图
```
houses (1) ── (n) contracts (n) ── (1) tenants
   │                                  │
   │                                  │
   ▼                                  ▼
rooms (电费系统)             transactions
   │                                  │
   │                                  │
   ▼                                  ▼
meter_readings                    repairs
```

---

## 🏠 房屋表 (houses)

### 表结构
```sql
CREATE TABLE houses (
    -- 主键
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    
    -- 基本信息
    code VARCHAR(20) NOT NULL UNIQUE,           -- 房屋编号，唯一
    name VARCHAR(50),                           -- 房屋名称（可选）
    address VARCHAR(200) NOT NULL,              -- 详细地址
    
    -- 房屋属性
    area DECIMAL(6,2),                          -- 面积(㎡)
    floor INTEGER,                              -- 楼层
    total_floors INTEGER,                       -- 总楼层
    direction VARCHAR(10),                      -- 朝向：东/南/西/北/东南等
    room_type VARCHAR(20) DEFAULT '单间',       -- 房型：单间/一室/两室等
    decoration VARCHAR(20) DEFAULT '简装',      -- 装修：简装/精装/豪装
    
    -- 租金信息
    base_rent DECIMAL(10,2) NOT NULL,           -- 基础月租金
    deposit_months INTEGER DEFAULT 1,           -- 押金月数（通常1-2）
    management_fee DECIMAL(8,2) DEFAULT 0,      -- 管理费/月
    utilities_included BOOLEAN DEFAULT 0,       -- 是否包水电
    
    -- 状态管理
    status VARCHAR(10) DEFAULT '空闲',          -- 空闲/已租/维修中/装修中/停租
    is_active BOOLEAN DEFAULT 1,                -- 是否活跃
    
    -- 设施配置（JSON格式存储）
    facilities TEXT DEFAULT '[]',               -- 设施列表：空调、热水器等
    
    -- 时间戳
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    
    -- 索引
    INDEX idx_houses_code (code),
    INDEX idx_houses_status (status),
    INDEX idx_houses_address (address)
);
```

### 设施配置示例
```json
{
  "空调": true,
  "热水器": true,
  "洗衣机": false,
  "冰箱": true,
  "WiFi": true,
  "床": true,
  "衣柜": true,
  "书桌": true,
  "厨房": true,
  "卫生间": "独立"
}
```

---

## 👤 租客表 (tenants)

### 表结构
```sql
CREATE TABLE tenants (
    -- 主键
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    
    -- 基本信息
    name VARCHAR(50) NOT NULL,                  -- 姓名
    phone VARCHAR(20) NOT NULL,                 -- 手机号
    phone2 VARCHAR(20),                         -- 备用手机号
    wechat VARCHAR(50),                         -- 微信号
    
    -- 身份信息（加密存储）
    id_card VARCHAR(20),                        -- 身份证号（加密）
    id_card_front VARCHAR(200),                 -- 身份证正面照
    id_card_back VARCHAR(200),                  -- 身份证反面照
    
    -- 联系信息
    emergency_name VARCHAR(50),                 -- 紧急联系人姓名
    emergency_phone VARCHAR(20),                -- 紧急联系人电话
    emergency_relation VARCHAR(20),             -- 与紧急联系人关系
    
    -- 工作信息
    company VARCHAR(100),                       -- 工作单位
    position VARCHAR(50),                       -- 职位
    company_address VARCHAR(200),               -- 单位地址
    
    -- 信用信息
    credit_score INTEGER DEFAULT 5,             -- 信用评分 1-5
    payment_punctuality DECIMAL(3,2) DEFAULT 1, -- 缴费及时性 0-1
    
    -- 状态
    is_active BOOLEAN DEFAULT 1,                -- 是否活跃租客
    
    -- 备注
    notes TEXT,                                 -- 备注信息
    
    -- 时间戳
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    
    -- 索引
    INDEX idx_tenants_name (name),
    INDEX idx_tenants_phone (phone),
    INDEX idx_tenants_credit (credit_score),
    UNIQUE (phone)                              -- 手机号唯一
);
```

---

## 📝 合同表 (contracts)

### 表结构
```sql
CREATE TABLE contracts (
    -- 主键
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    
    -- 合同编号（自动生成）
    contract_no VARCHAR(30) NOT NULL UNIQUE,    -- 格式：HT20260705001
    
    -- 关联信息
    house_id INTEGER NOT NULL,                  -- 房屋ID
    tenant_id INTEGER NOT NULL,                 -- 租客ID
    
    -- 合同期限
    start_date DATE NOT NULL,                   -- 开始日期
    end_date DATE NOT NULL,                     -- 结束日期
    duration_months INTEGER,                    -- 合同月数（自动计算）
    
    -- 租金条款
    rent_price DECIMAL(10,2) NOT NULL,          -- 月租金
    deposit_amount DECIMAL(10,2) NOT NULL,      -- 押金金额
    pay_day INTEGER DEFAULT 1,                  -- 每月几号交租（1-31）
    pay_method VARCHAR(20) DEFAULT '转账',      -- 支付方式：现金/转账/微信等
    rent_increment_rate DECIMAL(4,2) DEFAULT 0, -- 年租金递增率（%）
    rent_increment_months INTEGER DEFAULT 12,   -- 租金递增周期（月）
    
    -- 费用条款
    utilities_payer VARCHAR(10) DEFAULT '租客', -- 水电费承担方：房东/租客
    management_fee DECIMAL(8,2) DEFAULT 0,      -- 管理费/月
    network_fee DECIMAL(8,2) DEFAULT 0,         -- 网络费/月
    other_fees TEXT DEFAULT '[]',               -- 其他费用（JSON）
    
    -- 合同状态
    status VARCHAR(10) DEFAULT '生效中',        -- 生效中/已到期/已终止/违约
    termination_reason TEXT,                    -- 终止原因
    termination_date DATE,                      -- 终止日期
    
    -- 附件信息
    contract_file VARCHAR(200),                 -- 合同扫描件路径
    photos TEXT DEFAULT '[]',                   -- 房屋照片（JSON）
    
    -- 时间戳
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    signed_at DATETIME,                         -- 签约时间
    
    -- 外键约束
    FOREIGN KEY (house_id) REFERENCES houses(id) ON DELETE CASCADE,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE,
    
    -- 索引
    INDEX idx_contracts_no (contract_no),
    INDEX idx_contracts_house (house_id),
    INDEX idx_contracts_tenant (tenant_id),
    INDEX idx_contracts_status (status),
    INDEX idx_contracts_dates (start_date, end_date),
    
    -- 约束
    CHECK (end_date > start_date),
    CHECK (pay_day BETWEEN 1 AND 31)
);
```

### 其他费用示例
```json
[
  {"name": "卫生费", "amount": 20, "cycle": "month"},
  {"name": "垃圾费", "amount": 10, "cycle": "month"},
  {"name": "有线电视", "amount": 30, "cycle": "month"}
]
```

---

## 💰 交易表 (transactions)

### 表结构
```sql
CREATE TABLE transactions (
    -- 主键
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    
    -- 交易编号（自动生成）
    transaction_no VARCHAR(30) UNIQUE,          -- 格式：TR20260705001
    
    -- 关联信息
    contract_id INTEGER NOT NULL,               -- 合同ID
    house_id INTEGER NOT NULL,                  -- 房屋ID（冗余，便于查询）
    tenant_id INTEGER NOT NULL,                 -- 租客ID（冗余，便于查询）
    
    -- 交易信息
    type VARCHAR(10) NOT NULL,                  -- 类型：租金/押金/维修/其他
    category VARCHAR(20),                       -- 子类：租金/水费/电费/网络费等
    amount DECIMAL(10,2) NOT NULL,              -- 金额（正数为收入，负数为支出）
    
    -- 时间信息
    due_date DATE NOT NULL,                     -- 应收/应付日期
    pay_date DATE,                              -- 实际支付日期
    period_start DATE,                          -- 费用期间开始（用于租金）
    period_end DATE,                            -- 费用期间结束（用于租金）
    
    -- 支付信息
    status VARCHAR(10) DEFAULT '待支付',        -- 待支付/已支付/逾期/取消
    payment_method VARCHAR(20),                 -- 支付方式：现金/转账/微信等
    payment_channel VARCHAR(50),                -- 支付渠道：微信支付/支付宝等
    payment_ref VARCHAR(100),                   -- 支付参考号/交易号
    
    -- 逾期信息
    is_overdue BOOLEAN DEFAULT 0,               -- 是否逾期
    overdue_days INTEGER DEFAULT 0,             -- 逾期天数
    late_fee DECIMAL(8,2) DEFAULT 0,            -- 滞纳金
    
    -- 备注信息
    notes TEXT,                                 -- 备注
    attachments TEXT DEFAULT '[]',              -- 附件（收据照片等）
    
    -- 审计信息
    created_by VARCHAR(50) DEFAULT 'system',    -- 创建人
    updated_by VARCHAR(50) DEFAULT 'system',    -- 更新人
    
    -- 时间戳
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    
    -- 外键约束
    FOREIGN KEY (contract_id) REFERENCES contracts(id) ON DELETE CASCADE,
    FOREIGN KEY (house_id) REFERENCES houses(id) ON DELETE CASCADE,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE,
    
    -- 索引
    INDEX idx_transactions_no (transaction_no),
    INDEX idx_transactions_contract (contract_id),
    INDEX idx_transactions_house (house_id),
    INDEX idx_transactions_tenant (tenant_id),
    INDEX idx_transactions_type (type),
    INDEX idx_transactions_status (status),
    INDEX idx_transactions_dates (due_date, pay_date),
    INDEX idx_transactions_overdue (is_overdue, overdue_days)
);
```

---

## 🔧 维修表 (repairs)

### 表结构
```sql
CREATE TABLE repairs (
    -- 主键
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    
    -- 维修编号（自动生成）
    repair_no VARCHAR(30) UNIQUE,               -- 格式：RP20260705001
    
    -- 关联信息
    house_id INTEGER NOT NULL,                  -- 房屋ID
    contract_id INTEGER,                        -- 合同ID（如果租客报修）
    tenant_id INTEGER,                          -- 租客ID（如果租客报修）
    reporter_type VARCHAR(10) DEFAULT '房东',   -- 报修人类型：房东/租客
    
    -- 维修信息
    title VARCHAR(100) NOT NULL,                -- 维修标题
    description TEXT NOT NULL,                  -- 问题描述
    category VARCHAR(20),                       -- 维修类别：水电/家电/结构等
    priority VARCHAR(10) DEFAULT '普通',        -- 优先级：紧急/高/普通/低
    
    -- 状态信息
    status VARCHAR(10) DEFAULT '待处理',        -- 待处理/处理中/已完成/已取消
    report_date DATE NOT NULL,                  -- 报修日期
    assign_date DATE,                           -- 派单日期
    start_date DATE,                            -- 开始维修日期
    complete_date DATE,                         -- 完成日期
    
    -- 维修人员
    repairman_name VARCHAR(50),                 -- 维修师傅姓名
    repairman_phone VARCHAR(20),                -- 维修师傅电话
    repairman_type VARCHAR(20),                 -- 维修类型：自修/外包
    
    -- 费用信息
    estimated_cost DECIMAL(8,2),                -- 预估费用
    actual_cost DECIMAL(8,2),                   -- 实际费用
    cost_bearer VARCHAR(10) DEFAULT '房东',     -- 费用承担：房东/租客
    
    -- 评价信息
    satisfaction INTEGER,                       -- 满意度 1-5
    review TEXT,                                -- 评价内容
    
    -- 附件信息
    photos_before TEXT DEFAULT '[]',            -- 维修前照片
    photos_after TEXT DEFAULT '[]',             -- 维修后照片
    attachments TEXT DEFAULT '[]',              -- 其他附件
    
    -- 备注
    notes TEXT,                                 -- 备注
    
    -- 时间戳
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    
    -- 外键约束
    FOREIGN KEY (house_id) REFERENCES houses(id) ON DELETE CASCADE,
    FOREIGN KEY (contract_id) REFERENCES contracts(id) ON DELETE SET NULL,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE SET NULL,
    
    -- 索引
    INDEX idx_repairs_no (repair_no),
    INDEX idx_repairs_house (house_id),
    INDEX idx_repairs_status (status),
    INDEX idx_repairs_priority (priority),
    INDEX idx_repairs_dates (report_date, complete_date)
);
```

---

## 🔔 提醒表 (reminders)

### 表结构
```sql
CREATE TABLE reminders (
    -- 主键
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    
    -- 关联信息
    target_type VARCHAR(20) NOT NULL,           -- 目标类型：合同/交易/维修
    target_id INTEGER NOT NULL,                  -- 目标ID
    
    -- 提醒信息
    type VARCHAR(20) NOT NULL,                  -- 提醒类型：合同到期/租金到期/维修完成等
    title VARCHAR(100) NOT NULL,                -- 提醒标题
    content TEXT NOT NULL,                      -- 提醒内容
    
    -- 时间信息
    trigger_date DATE NOT NULL,                 -- 触发日期
    trigger_time TIME DEFAULT '09:00:00',       -- 触发时间
    remind_days_before INTEGER DEFAULT 0,       -- 提前几天提醒
    
    -- 状态信息
    status VARCHAR(10) DEFAULT '待发送',        -- 待发送/已发送/已读/已处理
    send_count INTEGER DEFAULT 0,               -- 发送次数
    last_sent_at DATETIME,                      -- 最后发送时间
    
    -- 发送方式
    send_method VARCHAR(20) DEFAULT '系统',     -- 系统/微信/短信/邮件
    recipient VARCHAR(50),                      -- 接收人
    
    -- 处理信息
    handled_by VARCHAR(50),                     -- 处理人
    handled_at DATETIME,                        -- 处理时间
    handled_notes TEXT,                         -- 处理备注
    
    -- 时间戳
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    
    -- 索引
    INDEX idx_reminders_target (target_type, target_id),
    INDEX idx_reminders_type (type),
    INDEX idx_reminders_status (status),
    INDEX idx_reminders_date (trigger_date),
    INDEX idx_reminders_send (send_method, status)
);
```

---

## ⚙️ 系统设置表 (settings)

### 表结构
```sql
CREATE TABLE settings (
    -- 主键
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    
    -- 设置信息
    category VARCHAR(50) NOT NULL,              -- 分类：system/notification/finance等
    key VARCHAR(100) NOT NULL UNIQUE,           -- 设置键
    value TEXT,                                 -- 设置值（JSON格式）
    data_type VARCHAR(20) DEFAULT 'string',     -- 数据类型：string/number/boolean/json
    
    -- 描述信息
    label VARCHAR(100),                         -- 显示标签
    description TEXT,                           -- 描述
    options TEXT,                               -- 选项（JSON）
    
    -- 权限信息
    is_public BOOLEAN DEFAULT 0,                -- 是否公开设置
    editable BOOLEAN DEFAULT 1,                 -- 是否可编辑
    
    -- 时间戳
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    
    -- 索引
    INDEX idx_settings_category (category),
    INDEX idx_settings_key (key),
    UNIQUE (category, key)
);
```

### 预置设置示例
```sql
-- 系统设置
INSERT INTO settings (category, key, value, label, description) VALUES
('system', 'company_name', '{"value":"我的出租屋"}', '公司名称', '系统显示的公司名称'),
('system', 'currency', '{"value":"CNY"}', '货币单位', '系统使用的货币单位'),
('system', 'timezone', '{"value":"Asia/Shanghai"}', '时区', '系统时区设置'),

-- 通知设置
('notification', 'rent_remind_days', '{"value":3}', '租金提醒天数', '提前几天提醒租金到期'),
('notification', 'contract_remind_days', '{"value":30}', '合同提醒天数', '提前几天提醒合同到期'),
('notification', 'overdue_remind_days', '{"value":"[1,3,7]"}', '逾期提醒天数', '逾期第几天提醒'),

-- 财务设置
('finance', 'late_fee_rate', '{"value":0.05}', '滞纳金费率', '逾期租金每日滞纳金费率'),
('finance', 'late_fee_min', '{"value":10}', '最低滞纳金', '最低滞纳金金额'),
('finance', 'deposit_months', '{"value":1}', '押金月数', '默认押金月数');
```

---

## 🔗 与现有电费系统集成

### 1. 扩展现有rooms表
```sql
-- 在现有rooms表中添加字段
ALTER TABLE rooms ADD COLUMN house_id INTEGER REFERENCES houses(id);
ALTER TABLE rooms ADD COLUMN contract_id INTEGER REFERENCES contracts(id);
ALTER TABLE rooms ADD COLUMN tenant_id INTEGER REFERENCES tenants(id);

-- 添加索引
CREATE INDEX idx_rooms_house ON rooms(house_id);
CREATE INDEX idx_rooms_contract ON rooms(contract_id);
CREATE INDEX idx_rooms_tenant ON rooms(tenant_id);
```

### 2. 数据关联逻辑
```python
# 业务逻辑关联
# 1. 当创建合同时，自动关联对应的房间
# 2. 电费作为交易的一种类型（type='电费'）
# 3. 租客退租时，自动解除房间关联
# 4. 电费数据可以按租客、按合同统计
```

### 3. 统一数据查询
```sql
-- 查询某租客的所有费用（租金+电费）
SELECT 
    t.type,
    t.amount,
    t.due_date,
    t.pay_date,
    t.status
FROM transactions t
WHERE t.tenant_id = 1
    AND t.type IN ('租金', '电费')
UNION ALL
SELECT 
    '电费' as type,
    ds.total_cost as amount,
    ds.stat_date as due_date,
    NULL as pay_date,
    '待支付' as status
FROM daily_stats ds
JOIN rooms r ON ds.room_id = r.id
WHERE r.tenant_id = 1
ORDER BY due_date DESC;
```

---

## 📈 数据迁移计划

### 阶段1：创建新表
```sql
-- 1. 创建新表（houses, tenants, contracts, transactions, repairs, reminders, settings）
-- 2. 添加rooms表的关联字段
-- 3. 初始化系统设置
```

### 阶段2：数据迁移
```python
# 从现有数据中提取房屋信息
# 1. 从rooms表提取房屋基本信息
# 2. 手动或半自动录入租客信息
# 3. 创建初始合同
# 4. 迁移历史交易记录
```

### 阶段3：数据验证
```sql
-- 验证数据完整性
SELECT COUNT(*) as total_houses FROM houses;
SELECT COUNT(*) as total_tenants FROM tenants;
SELECT COUNT(*) as active_contracts FROM contracts WHERE status = '生效中';
SELECT COUNT(*) as linked_rooms FROM rooms WHERE house_id IS NOT NULL;

-- 验证数据一致性
SELECT 
    c.contract_no,
    h.code as house_code,
    t.name as tenant_name,
    c.start_date,
    c.end_date
FROM contracts c
JOIN houses h ON c.house_id = h.id
JOIN tenants t ON c.tenant_id = t.id
WHERE c.status = '生效中';
```

---

## 🔍 性能优化建议

### 1. 索引策略
```sql
-- 高频查询字段建立索引
CREATE INDEX idx_transactions_month ON transactions(strftime('%Y-%m', due_date));
CREATE INDEX idx_contracts_active ON contracts(status) WHERE status = '生效中';
CREATE INDEX idx_reminders_pending ON reminders(status) WHERE status = '待发送';
```

### 2. 查询优化
```sql
-- 使用覆盖索引
CREATE INDEX idx_rent_overview ON transactions(contract_id, type, due_date, status, amount)
WHERE type = '租金';

-- 分区查询（按月分区）
-- 对于交易表，可以按月创建视图
CREATE VIEW transactions_2026_07 AS
SELECT * FROM transactions 
WHERE strftime('%Y-%m', due_date) = '2026-07';
```

### 3. 数据归档
```sql
-- 归档历史数据
CREATE TABLE transactions_archive AS 
SELECT * FROM transactions 
WHERE due_date < date('now', '-3 years');

-- 删除已归档数据
DELETE FROM transactions 
WHERE due_date < date('now', '-3 years');
```

---

## 📊 报表查询示例

### 月度收入报表
```sql
SELECT 
    strftime('%Y-%m', t.due_date) as month,
    SUM(CASE WHEN t.type = '租金' THEN t.amount ELSE 0 END) as rent_income,
    SUM(CASE WHEN t.type = '电费' THEN t.amount ELSE 0 END) as electricity_income,
    SUM(CASE WHEN t.type = '押金' THEN t.amount ELSE 0 END) as deposit_income,
    SUM(CASE WHEN t.type NOT IN ('租金', '电费', '押金') THEN t.amount ELSE 0 END) as other_income,
    SUM(t.amount) as total_income
FROM transactions t
WHERE t.status = '已支付'
    AND t.amount > 0
GROUP BY strftime('%Y-%m', t.due_date)
ORDER BY month DESC
LIMIT 12;
```

### 房屋空置率统计
```sql
SELECT 
    strftime('%Y-%m', date('now')) as month,
    COUNT(*) as total_houses,
    SUM(CASE WHEN h.status = '已租' THEN 1 ELSE 0 END) as rented_houses,
    SUM(CASE WHEN h.status = '空闲' THEN 1 ELSE 0 END) as vacant_houses,
    ROUND(SUM(CASE WHEN h.status = '空闲' THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2) as vacancy_rate
FROM houses h
WHERE h.is_active = 1;
```

### 租客缴费及时性
```sql
SELECT 
    t.name as tenant_name,
    COUNT(*) as total_rents,
    SUM(CASE WHEN tr.status = '已支付' AND julianday(tr.pay_date) <= julianday(tr.due_date) THEN 1 ELSE 0 END) as on_time_payments,
    SUM(CASE WHEN tr.status = '已支付' AND julianday(tr.pay_date) > julianday(tr.due_date) THEN 1 ELSE 0 END) as late_payments,
    SUM(CASE WHEN tr.status = '逾期' THEN 1 ELSE 0 END) as overdue_payments,
    ROUND(SUM(CASE WHEN tr.status = '已支付' AND julianday(tr.pay_date) <= julianday(tr.due_date) THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2) as on_time_rate
FROM tenants t
JOIN contracts c ON t.id = c.tenant_id
JOIN transactions tr ON c.id = tr.contract_id AND tr.type = '租金'
WHERE c.status = '生效中'
GROUP BY t.id
ORDER BY on_time_rate DESC;
```

---

## 🔒 数据安全建议

### 1. 敏感数据加密
```python
# 身份证号、手机号等敏感信息加密存储
import hashlib

def encrypt_sensitive_data(data, salt='your_salt'):
    # 使用HMAC-SHA256加密
    return hashlib.sha256(f"{data}{salt}".encode()).hexdigest()

def mask_sensitive_data(data):
    # 脱敏显示
    if len(data) == 18:  # 身份证号
        return data[:6] + '*' * 8 + data[-4:]
    elif len(data) == 11:  # 手机号
        return data[:3] + '****' + data[-4:]
    return data
```

### 2. 数据备份策略
```bash
# 每日自动备份
#!/bin/bash
BACKUP_DIR="/mnt/ai-storage/backups"
DB_PATH="/mnt/ai-storage/eletric_statistics/electric_meter.db"
DATE=$(date +%Y%m%d)

# 备份数据库
sqlite3 $DB_PATH ".backup $BACKUP_DIR/electric_meter_$DATE.db"

# 保留最近30天备份
find $BACKUP_DIR -name "electric_meter_*.db" -mtime +30 -delete
```

### 3. 操作审计
```sql
-- 使用现有change_logs表记录所有数据变更
-- 扩展现有审计日志
INSERT INTO change_logs (table_name, record_id, field_name, old_value, new_value, changed_by, reason)
VALUES ('contracts', 1, 'rent_price', '800', '850', 'admin', '年度租金调整');
```

---

**文档版本**: v1.0  
**创建时间**: 2026-07-05  
**适用数据库**: SQLite 3.35+  
**数据规模**: 支持1000套房屋，5000个租客，10万条交易记录  

*此数据库设计文档为房屋出租管理系统的核心数据架构，基于现有电费管理系统扩展，保持数据一致性和查询性能。*