房东出租房管理系统   
## 一、整体架构设计

### 1.1 设计原则

| 原则 | 说明 |
|------|------|
| **最小改动** | 现有电费功能完全不动，新增功能独立于现有功能 |
| **最大复用** | 抄表、对账、统计等核心逻辑抽象为公共模块，水电共用 |
| **渐进扩展** | 先水电，再房租，最后公共支出和财务对账 |
| **数据隔离** | 通过 `resource_type` 字段区分不同类型数据 |

### 1.2 整体架构图

```
┌─────────────────────────────────────────────────────────────────────┐
│                          展示层（Web + App）                       │
├─────────────────────────────────────────────────────────────────────┤
│  电费模块  │  水费模块  │  房租模块  │  财务对账  │  公共支出     │
├─────────────────────────────────────────────────────────────────────┤
│                        业务逻辑层（服务层）                         │
├─────────────────────────────────────────────────────────────────────┤
│  表计服务  │  读数服务  │  对账服务  │  账单服务  │  统计服务     │
├─────────────────────────────────────────────────────────────────────┤
│                        数据访问层（DAO层）                          │
├─────────────────────────────────────────────────────────────────────┤
│                        SQLite / PostgreSQL                         │
└─────────────────────────────────────────────────────────────────────┘
```

### 1.3 模块划分

| 模块 | 复用程度 | 说明 |
|------|---------|------|
| **电费模块** | ✅ 完全保留 | 现有功能完全不动，作为参考实现 |
| **水费模块** | 🔄 高复用 | 复用抄表、表计管理、对账逻辑，仅差异配置 |
| **房租模块** | ✨ 全新 | 租约管理、收租记录、逾期提醒 |
| **财务对账** | ✨ 全新 | 应收 vs 实收 缺口分析，两条线对比 |
| **公共支出** | ✨ 全新 | 电梯维保、网络费、维修费等 |
| **系统设置** | 🔄 部分复用 | 扩展房间标签、资源类型配置、单价配置 |

### 1.4 代码复用策略

```
现有代码                            复用/扩展方式
─────────────────────────────────────────────────
routes/smart_meter.py          → 扩展 resource_type 参数
utils/llm_client.py            → 直接复用（水表识别同样适用）
utils/ocr_client.py            → 直接复用
models/meter_readings          → 增加字段 resource_type, meter_id
models/rooms                   → 增加字段 cost_owner
routes/reconciliation.py       → 水费对账复用结构（简化版）
templates/smart_photo.html     → 水表拍照复用（增加表类型选择）
```

---

## 二、数据库设计

### 2.1 现有表（保留不变）

| 表名 | 说明 | 是否修改 |
|------|------|---------|
| `rooms` | 房间信息 | ✅ 增加 `cost_owner` 字段 |
| `meter_points` | 抄表点位 | ✅ 保持不变 |
| `meter_readings` | 抄表读数 | ✅ 增加 `resource_type`, `meter_id` 字段 |
| `daily_stats` | 每日统计 | ✅ 增加 `resource_type` 字段 |
| `power_company_daily` | 供电局每日数据 | ✅ 保持不变 |
| `power_company_bills` | 供电局区间账单 | ✅ 保持不变 |

### 2.2 新增表（水电模块）

```sql
-- 1. 资源类型字典（电/冷水/热水）
CREATE TABLE resource_types (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT UNIQUE NOT NULL,          -- 'electric', 'cold_water', 'hot_water'
    name TEXT NOT NULL,                  -- '电费', '冷水费', '热水费'
    unit TEXT,                           -- '度', '吨'
    default_price REAL,
    sort_order INTEGER,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

-- 2. 表计管理（统一管理电表、水表）
CREATE TABLE meters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id INTEGER NOT NULL,
    resource_type TEXT NOT NULL,          -- 'electric', 'cold_water', 'hot_water'
    meter_number TEXT,
    initial_reading REAL DEFAULT 0,
    current_reading REAL,
    current_reading_date TEXT,
    unit_price REAL,
    status TEXT DEFAULT 'active',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (room_id) REFERENCES rooms(id)
);

-- 3. 换表记录
CREATE TABLE meter_replacements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id INTEGER NOT NULL,
    old_meter_id INTEGER NOT NULL,
    new_meter_id INTEGER NOT NULL,
    old_final_reading REAL,
    new_initial_reading REAL,
    replacement_date TEXT,
    reason TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (room_id) REFERENCES rooms(id),
    FOREIGN KEY (old_meter_id) REFERENCES meters(id),
    FOREIGN KEY (new_meter_id) REFERENCES meters(id)
);

-- 4. 外部账单（统一供电局/自来水公司）
CREATE TABLE external_bills (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    resource_type TEXT NOT NULL,          -- 'electric', 'cold_water', 'hot_water'
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    total_usage REAL,
    total_amount REAL,
    bill_date TEXT,
    note TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
```

### 2.3 新增表（房租模块）

```sql
-- 5. 租约记录
CREATE TABLE tenancy_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id INTEGER NOT NULL,
    tenant_name TEXT,
    tenant_phone TEXT,
    start_date TEXT NOT NULL,
    end_date TEXT,                        -- NULL 表示进行中
    monthly_rent REAL NOT NULL,
    deposit REAL,
    billing_mode TEXT DEFAULT 'monthly',  -- 'monthly' / 'term'
    status TEXT DEFAULT 'active',         -- 'active' / 'ended' / 'pending'
    note TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (room_id) REFERENCES rooms(id)
);

-- 6. 应收账单（每月自动生成）
CREATE TABLE rent_bills (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id INTEGER NOT NULL,
    tenancy_id INTEGER,
    bill_month TEXT NOT NULL,             -- '2026-07'
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    rent_amount REAL DEFAULT 0,
    electricity_amount REAL DEFAULT 0,
    cold_water_amount REAL DEFAULT 0,
    hot_water_amount REAL DEFAULT 0,
    public_share_amount REAL DEFAULT 0,
    other_amount REAL DEFAULT 0,
    total_amount REAL DEFAULT 0,
    status TEXT DEFAULT 'pending',        -- 'pending' / 'partial' / 'paid' / 'waived'
    generated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (room_id) REFERENCES rooms(id),
    FOREIGN KEY (tenancy_id) REFERENCES tenancy_records(id)
);

-- 7. 实收记录
CREATE TABLE payment_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id INTEGER NOT NULL,
    bill_id INTEGER,
    tenancy_id INTEGER,
    amount REAL NOT NULL,
    payment_date TEXT,
    payment_method TEXT,                  -- 'cash' / 'wechat' / 'alipay' / 'bank'
    note TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (room_id) REFERENCES rooms(id),
    FOREIGN KEY (bill_id) REFERENCES rent_bills(id),
    FOREIGN KEY (tenancy_id) REFERENCES tenancy_records(id)
);

-- 8. 押金记录
CREATE TABLE deposit_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id INTEGER NOT NULL,
    tenancy_id INTEGER NOT NULL,
    amount REAL NOT NULL,
    received_date TEXT NOT NULL,
    refund_date TEXT,
    refund_amount REAL,
    deduction_note TEXT,
    status TEXT DEFAULT 'active',         -- 'active' / 'refunded' / 'partial'
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (room_id) REFERENCES rooms(id),
    FOREIGN KEY (tenancy_id) REFERENCES tenancy_records(id)
);
```

### 2.4 新增表（公共支出模块）

```sql
-- 9. 公共支出
CREATE TABLE public_expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    expense_type TEXT NOT NULL,           -- 'elevator_maintenance', 'network', 'public_water', 'public_electric', 'other'
    amount REAL NOT NULL,
    expense_date TEXT NOT NULL,
    note TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

-- 10. 维修费
CREATE TABLE repair_expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id INTEGER,
    tenant_name TEXT,
    repair_item TEXT NOT NULL,
    amount REAL NOT NULL,
    cost_owner TEXT DEFAULT 'landlord',   -- 'landlord' / 'tenant'
    repair_date TEXT NOT NULL,
    repair_person TEXT,
    note TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (room_id) REFERENCES rooms(id)
);
```

---

## 三、功能设计

### 3.1 导航结构（Web端）

```
首页（综合总览）｜ 电 ｜ 水 ｜ 房租 ｜ 财务对账 ｜ 公共支出 ｜ 系统设置
```

### 3.2 各模块功能清单

#### 首页（综合总览）

```
┌─────────────────────────────────────────────────────────────┐
│  📊 本月综合总览（2026-07）                                │
│  时间筛选：今日 | 本周 | 本月 | 自定义                    │
├─────────────────────────────────────────────────────────────┤
│  总收入：¥8,500  │  总支出：¥1,230  │  净收益：¥7,270   │
├─────────────────────────────────────────────────────────────┤
│  💡 电费概览      💧 水费概览      🏠 房租概览           │
│  用电 915.6度    用水 45.3吨      应收 ¥8,500             │
│  电费 ¥915.6     水费 ¥203.7      实收 ¥8,200             │
│  较上月 +5.2%    较上月 +2.1%     逾期 ¥300               │
├─────────────────────────────────────────────────────────────┤
│  ⚠️ 异常提醒                                              │
│  · 202室 用电量环比突增 120%，建议排查                     │
│  · 201室 房租逾期 15 天                                   │
│  · 公共支出环比上涨 30%，电梯维保费本月已发生              │
└─────────────────────────────────────────────────────────────┘
```

#### 电费模块（完全保留现有功能）

```
📊 用电总览（首页）
📷 智能抄表（拍照识别电表）
📝 手动录入
🔌 供电局对账
📋 电表管理（换表/重置/单价）
📈 用电记录（历史查询）
```

#### 水费模块（复用用电结构）

```
📊 用水总览（首页）
   └── 冷水/热水分别统计
📷 智能抄表（拍照识别水表）
   └── 选择冷水表/热水表
📝 手动录入
   └── 选择冷水/热水
💧 自来水公司对账（月度账单）
   └── 无日度趋势图，仅月度
📋 水表管理（换表/重置/冷热水单价）
📈 用水记录（历史查询）
```

#### 房租模块

```
🏠 租约列表
   └── 按房间/按租客查看
➕ 新增租约
   └── 租客、起始日、结束日、月租金、押金
📋 收租记录
   └── 按房间/按月查看
📊 租金报表
   └── 按房间/按月汇总
🔔 逾期提醒
   └── 逾期列表 + 一键催收
```

#### 财务对账模块（核心）

```
📊 财务对账总览
   ├── 顶部：应收/实收/缺口/净收益
   ├── 月度趋势图（应收 vs 实收）
   ├── 缺口明细列表（按房间/租客）
   └── 操作：催收、标记已收、查看详情
📈 年度汇总
   └── 全年逐月趋势 + 年度汇总表
📋 对账明细
   └── 按房间查看每条账单的应收/实收状态
```

#### 公共支出模块

```
📋 公共支出录入
   └── 电梯维保、网络费、公共水电、其他
📊 公共支出汇总
   └── 按月/按类型统计
📈 公共支出趋势
   └── 月度走势图
🔧 维修费管理
   └── 录入维修费（房间、项目、金额、承担方）
```

#### 系统设置

```
🏠 房间管理
   └── 增加 cost_owner 标签（租客/房东/公共）
⚙️ 资源类型配置
   └── 电、冷水、热水 的单价、单位
📋 表计管理
   └── 查看所有电表/水表
🔧 费用归属配置
   └── 公共分摊规则（房东承担/平摊）
📅 抄表日设置
   └── 每月1号 / 自定义
```

### 3.3 核心业务规则

| 业务场景 | 处理规则 |
|----------|---------|
| **租约创建** | 记录租客、起始日、月租金、押金。起始日若在月中，首月房租按天折算 |
| **每月1号** | 系统自动生成所有 active 租约的“应收账单”（房租 + 水电 + 公共分摊） |
| **水电抄表** | 拍照识别或手动录入，自动计算用量（当前读数 - 上次读数） |
| **收款确认** | 房东标记“已收”，记录金额、方式、时间，更新账单状态 |
| **退租结算** | 自动计算应收（租金+水电），抵扣押金，生成结算单 |
| **换表** | 记录旧表终止读数 + 新表起始读数，后续用量从新表读数计算 |
| **读数为空** | 标记为“待抄表”，不生成账单，提醒房东补录 |
| **逾期提醒** | 超过缴费日 7 天自动标记逾期，红色高亮 |

### 3.4 与现有功能的复用关系

| 现有功能 | 如何复用 |
|----------|---------|
| `routes/smart_meter.py` | 扩展 `resource_type` 参数，支持电/冷水/热水 |
| `utils/llm_client.py` | 直接复用，水表识别同样适用 |
| `utils/ocr_client.py` | 直接复用 |
| `routes/reconciliation.py` | 水费对账复用结构，简化（无日度数据） |
| `templates/smart_photo.html` | 水表拍照复用，增加“选择表类型” |
| `utils/calc.py` | 部分复用，扩展到水费统计 |

---

## 四、实施路线图

| 阶段 | 内容 | 预估时间 | 依赖 |
|------|------|---------|------|
| **Phase 1** | 数据库迁移 + 基础模型 | 1 天 | 无 |
| **Phase 2** | 水表抄表（智能+手动） | 2 天 | Phase 1 |
| **Phase 3** | 租约管理（CRUD） | 2 天 | Phase 1 |
| **Phase 4** | 应收账单生成 | 2 天 | Phase 2, 3 |
| **Phase 5** | 实收记录 + 缺口分析 | 2 天 | Phase 4 |
| **Phase 6** | 公共支出 + 维修费 | 1 天 | Phase 1 |
| **Phase 7** | 水费对账 | 1 天 | Phase 2 |
| **Phase 8** | 综合首页改造 | 1 天 | Phase 5, 6, 7 |
| **Phase 9** | 财务对账总览（核心页面） | 2 天 | Phase 5, 6, 7 |

**总计约 14 天**（含测试和联调）

---

如上这个是一个房租管理系统的设计文档
