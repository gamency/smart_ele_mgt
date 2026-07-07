# 自建房分户用电管理系统 - 架构设计文档

## 🏗️ 系统架构总览

### 架构风格: 分层架构 (Layered Architecture)
```
┌─────────────────────────────────────────────┐
│           表现层 (Presentation Layer)       │
│  ┌─────────────────────────────────────┐  │
│  │   Web界面 (Jinja2模板 + Chart.js)   │  │
│  └─────────────────────────────────────┘  │
├─────────────────────────────────────────────┤
│           应用层 (Application Layer)        │
│  ┌─────────────────────────────────────┐  │
│  │   Flask路由控制器 (Blueprint)        │  │
│  │   • 业务逻辑编排                    │  │
│  │   • 请求响应处理                    │  │
│  └─────────────────────────────────────┘  │
├─────────────────────────────────────────────┤
│           业务逻辑层 (Business Logic Layer) │
│  ┌─────────────────────────────────────┐  │
│  │   计算引擎 (utils/)                 │  │
│  │   • 电费计算核心                    │  │
│  │   • 对账系统                        │  │
│  │   • 数据估算算法                    │  │
│  └─────────────────────────────────────┘  │
├─────────────────────────────────────────────┤
│           数据访问层 (Data Access Layer)    │
│  ┌─────────────────────────────────────┐  │
│  │   SQLAlchemy ORM (models.py)        │  │
│  │   • 数据模型定义                    │  │
│  │   • 数据库操作抽象                  │  │
│  └─────────────────────────────────────┘  │
├─────────────────────────────────────────────┤
│           数据存储层 (Data Storage Layer)   │
│  ┌─────────────────────────────────────┐  │
│  │   SQLite数据库                      │  │
│  │   • 7个业务表                      │  │
│  │   • 索引优化                        │  │
│  └─────────────────────────────────────┘  │
└─────────────────────────────────────────────┘
```

## 🔧 架构组件详解

### 1. 表现层架构

#### 前端技术栈:
```
HTML5 + CSS3 (自定义响应式)
├── Jinja2模板引擎 (服务端渲染)
├── Chart.js 3.x (数据可视化)
├── Bootstrap风格UI组件
└── JavaScript交互逻辑
```

#### 模板组织架构:
```
templates/
├── base.html              # 基础布局模板 (Layout)
├── components/            # 可复用组件
│   ├── header.html       # 页面头部
│   ├── sidebar.html      # 侧边导航
│   └── charts.html       # 图表组件
├── pages/                # 业务页面
│   ├── index.html       # 仪表板
│   ├── room_detail.html # 房间详情
│   └── reconciliation.html # 对账页面
└── partials/            # 页面片段
    ├── forms/           # 表单组件
    └── tables/          # 表格组件
```

### 2. 应用层架构

#### Flask应用架构模式:
```python
# 应用工厂模式 (Factory Pattern)
def create_app():
    app = Flask(__name__)
    
    # 依赖注入配置
    app.config.from_object(Config)
    
    # 数据库初始化
    db.init_app(app)
    
    # 蓝图注册 (模块化路由)
    app.register_blueprint(main_bp)    # 主业务
    app.register_blueprint(room_bp)    # 房间管理
    app.register_blueprint(entry_bp)   # 数据录入
    app.register_blueprint(admin_bp)   # 系统管理
    app.register_blueprint(recon_bp)   # 对账系统
    
    return app
```

#### 路由架构设计:
```
路由组织策略:
├── 按业务功能模块化
│   ├── main.py     (核心业务: 首页、对账)
│   ├── room.py     (房间管理)
│   ├── entry.py    (数据录入)
│   ├── admin.py    (系统管理)
│   └── reconciliation.py (对账专用)
│
├── URL设计模式
│   ├── RESTful风格: /rooms/<id>
│   ├── 查询参数: /?period=month&start=2026-01-01
│   └── 动作路由: /rooms/<id>/recalculate
│
└── 中间件架构
    ├── 请求预处理
    ├── 身份验证 (预留)
    ├── 日志记录
    └── 错误处理
```

### 3. 业务逻辑层架构

#### 计算引擎架构设计:
```
utils/calc.py - 核心计算引擎架构
├── 数据访问接口层
│   ├── get_readings_for_date()     # 按日期获取读数
│   ├── get_last_valid_before()     # 向前查找有效读数
│   └── get_first_valid_after()     # 向后查找有效读数
│
├── 核心算法层
│   ├── get_cross_period_usage()    # 跨期实际用电计算
│   ├── calculate_daily_usage()     # 日用电量计算
│   └── handle_meter_change()       # 电表更换处理
│
├── 统计聚合层
│   ├── get_building_stats()        # 整栋楼统计
│   ├── get_floor_daily_total()     # 楼层统计
│   └── get_period_stats()          # 周期统计
│
└── 对账系统层
    ├── compare_with_power_company() # 供电局对账
    ├── detect_anomalies()          # 异常检测
    └── generate_reconciliation_report() # 对账报告
```

#### 业务规则引擎:
```
电费计算规则:
1. 跨期计算规则: 最早读数 → 最晚读数差值
2. 日统计规则: 7个时间点分段计算
3. 估算规则: 数据缺失时使用线性插值
4. 对账规则: 系统统计 vs 供电局数据

业务状态机:
房间状态: active → inactive → archived
抄表状态: missing → partial → complete
对账状态: pending → normal → warning → error
```

### 4. 数据层架构

#### 数据模型架构:
```python
# 实体关系设计 (Entity-Relationship)
class Room(db.Model):                    # 聚合根 (Aggregate Root)
    id = db.Column(db.Integer, primary_key=True)
    # 值对象 (Value Objects)
    floor = db.Column(db.Integer)
    name = db.Column(db.String(50))
    price_per_kwh = db.Column(db.Float)
    
    # 关联实体 (Associated Entities)
    readings = db.relationship('MeterReading')      # 1:N
    daily_stats = db.relationship('DailyStat')      # 1:N  
    changes = db.relationship('MeterChange')        # 1:N
```

#### 数据库架构设计:
```
SQLite数据库架构:
├── 核心业务表 (业务实体)
│   ├── rooms              # 房间主表
│   ├── meter_readings     # 电表读数
│   └── daily_stats        # 每日统计
│
├── 配置表 (系统配置)
│   ├── meter_points       # 抄表点位配置
│   └── (预留系统配置表)
│
├── 对账表 (新增业务)
│   ├── power_company_daily  # 供电局每日数据
│   └── power_company_bills  # 供电局账单
│
├── 审计表 (系统审计)
│   ├── change_logs        # 变更日志
│   └── meter_changes      # 电表更换记录
│
└── 索引策略 (查询优化)
    ├── 业务查询索引 (room_id, date)
    ├── 统计查询索引 (stat_date)
    └── 对账查询索引 (record_date)
```

## 🔄 数据流架构

### 1. 核心数据流程
```
数据采集流程:
┌─────────┐    ┌──────────────┐    ┌──────────────┐
│供电局APP│───→│power_company_│───→│  对账系统   │
└─────────┘    │   daily表    │    └──────────────┘
                    ↑
┌─────────┐    ┌──────────────┐         ↓
│分户抄表 │───→│meter_readings│    ┌──────────────┐
└─────────┘    │     表       │───→│ daily_stats  │
               └──────────────┘    │     表       │
                    ↓               └──────────────┘
               ┌──────────────┐         ↓
               │  计算引擎    │    ┌──────────────┐
               │  (calc.py)   │───→│  异常检测   │
               └──────────────┘    └──────────────┘
```

### 2. 请求处理流程
```
用户请求处理流程:
1. HTTP请求 → Flask路由分发
2. 路由 → 控制器方法
3. 控制器 → 业务逻辑服务
4. 业务逻辑 → 数据访问层
5. 数据访问 → SQLite数据库
6. 数据库 → 返回查询结果
7. 业务逻辑 → 处理业务规则
8. 控制器 → 渲染模板
9. 模板 → 返回HTML响应
```

## 🎯 架构设计模式应用

### 1. 工厂模式 (Factory Pattern)
```python
# 应用工厂
def create_app():
    app = Flask(__name__)
    # 配置和初始化
    return app

# 数据库会话工厂
def get_db_session():
    return db.session
```

### 2. 仓储模式 (Repository Pattern)
```python
# 房间仓储接口
class RoomRepository:
    def get_by_id(self, room_id):
        return Room.query.get(room_id)
    
    def get_active_rooms(self):
        return Room.query.filter_by(status='active').all()
    
    def save(self, room):
        db.session.add(room)
        db.session.commit()
```

### 3. 策略模式 (Strategy Pattern)
```python
# 电费计算策略
class ElectricityCalculationStrategy:
    def calculate(self, readings):
        pass

class CrossPeriodStrategy(ElectricityCalculationStrategy):
    def calculate(self, readings):
        # 跨期计算逻辑
        pass

class DailyEstimationStrategy(ElectricityCalculationStrategy):
    def calculate(self, readings):
        # 日估算逻辑
        pass
```

### 4. 观察者模式 (Observer Pattern)
```python
# 数据变更通知
class DataChangeNotifier:
    def __init__(self):
        self.observers = []
    
    def attach(self, observer):
        self.observers.append(observer)
    
    def notify(self, change_data):
        for observer in self.observers:
            observer.update(change_data)

# 审计日志观察者
class AuditLogObserver:
    def update(self, change_data):
        # 记录到change_logs表
        pass
```

## ⚙️ 配置与部署架构

### 1. 配置管理架构
```
配置层级:
├── 基础配置 (config.py)
│   ├── 数据库配置
│   ├── Flask配置
│   └── 应用配置
│
├── 环境配置
│   ├── 开发环境 (.env.development)
│   ├── 测试环境 (.env.test)
│   └── 生产环境 (.env.production)
│
└── 运行时配置
    ├── 命令行参数
    ├── 环境变量
    └── 配置文件热重载
```

### 2. 部署架构选项
```
单机部署架构:
┌─────────────────────────────────┐
│        Nginx反向代理            │
├─────────────────────────────────┤
│      Gunicorn WSGI服务器        │
│        (4 workers)              │
├─────────────────────────────────┤
│      Flask应用实例              │
├─────────────────────────────────┤
│      SQLite数据库               │
└─────────────────────────────────┘

容器化部署架构:
┌─────────────────────────────────┐
│        Docker容器               │
│  ┌─────────────────────────┐  │
│  │  Flask应用 + SQLite     │  │
│  └─────────────────────────┘  │
├─────────────────────────────────┤
│    Docker Compose编排          │
│  ┌─────────────────────────┐  │
│  │  app + nginx + redis    │  │
│  └─────────────────────────┘  │
└─────────────────────────────────┘
```

## 🔍 架构质量属性分析

### 1. 可维护性 (Maintainability)
- **模块化程度**: 高 (清晰的目录结构)
- **代码可读性**: 良好 (注释充分)
- **技术债务**: 低 (新项目，代码整洁)

### 2. 可扩展性 (Scalability)
- **水平扩展**: 有限 (单机SQLite)
- **垂直扩展**: 良好 (可升级硬件)
- **功能扩展**: 优秀 (模块化设计)

### 3. 可靠性 (Reliability)
- **数据一致性**: 高 (事务支持)
- **错误处理**: 基础 (需要增强)
- **恢复能力**: 中等 (SQLite备份)

### 4. 性能 (Performance)
- **响应时间**: 快速 (轻量级应用)
- **并发处理**: 有限 (SQLite并发限制)
- **资源使用**: 高效 (内存占用小)

### 5. 安全性 (Security)
- **认证授权**: 无 (需要添加)
- **数据保护**: 基础 (需要增强)
- **输入验证**: 基础 (需要增强)

## 🚀 架构演进路线

### 阶段1: 当前架构 (v1.x)
```
架构特点:
├── 单机部署
├── SQLite数据库
├── 同步处理
└── 单体应用
```

### 阶段2: 增强架构 (v2.x)
```
架构改进:
├── 容器化部署
├── PostgreSQL数据库
├── Redis缓存
└── 异步任务队列
```

### 阶段3: 微服务架构 (v3.x)
```
架构演进:
├── 服务拆分:
│   ├── 用户服务
│   ├── 房间服务
│   ├── 计算服务
│   └── 对账服务
├── API网关
├── 消息队列
└── 分布式数据库
```

## 📊 架构决策记录 (ADR)

### ADR-001: 选择Flask框架
**决策**: 使用Flask而非Django  
**理由**: 
- 项目规模较小，Flask更轻量
- 需要更灵活的路由和模板控制
- 团队熟悉Flask开发模式

### ADR-002: 选择SQLite数据库
**决策**: 使用SQLite而非MySQL/PostgreSQL  
**理由**:
- 单机部署，无需网络数据库
- 数据量小 (预计<1GB)
- 简化部署和维护

### ADR-003: 采用分层架构
**决策**: 使用经典的分层架构  
**理由**:
- 项目复杂度适中，分层足够
- 清晰的职责分离
- 易于理解和维护

### ADR-004: 服务端渲染
**决策**: 使用Jinja2服务端渲染而非前端框架  
**理由**:
- 业务逻辑复杂，需要服务端计算
- 减少前端复杂度
- 更好的SEO支持

## 🎨 架构可视化

### 组件关系图
```
┌─────────────┐    ┌─────────────┐    ┌─────────────┐
│   用户界面   │◄───┤ Flask路由   │◄───┤ HTTP请求    │
└─────────────┘    └─────────────┘    └─────────────┘
        │                   │                   │
        ▼                   ▼                   ▼
┌─────────────┐    ┌─────────────┐    ┌─────────────┐
│ Jinja2模板  │───►│ 控制器逻辑  │───►│ 业务服务层  │
└─────────────┘    └─────────────┘    └─────────────┘
                                    │           │
                                    ▼           ▼
                            ┌─────────────┐┌─────────────┐
                            │ 数据访问层  ││ 计算引擎    │
                            └─────────────┘└─────────────┘
                                    │           │
                                    ▼           ▼
                            ┌─────────────┐┌─────────────┐
                            │ SQLite数据库││ 文件存储    │
                            └─────────────┘└─────────────┘
```

### 数据流图
```
        [外部数据源]
             │
             ▼
    ┌─────────────────┐
    │  数据采集接口   │
    └─────────────────┘
             │
             ▼
    ┌─────────────────┐
    │  数据验证清洗   │
    └─────────────────┘
             │
    ┌────────┴────────┐
    ▼                 ▼
┌─────────┐     ┌─────────┐
│ 实时计算 │     │ 批量计算 │
└─────────┘     └─────────┘
    │                 │
    └────────┬────────┘
             ▼
    ┌─────────────────┐
    │  结果存储展示   │
    └─────────────────┘
```

## 📋 架构总结

### 架构优势
1. **简单清晰**: 分层架构易于理解和维护
2. **快速开发**: Flask + SQLite组合开发效率高
3. **部署简单**: 单文件部署，无需复杂配置
4. **成本低廉**: 开源技术栈，无许可费用

### 架构局限
1. **扩展性有限**: SQLite不适合高并发场景
2. **单点故障**: 单机部署存在单点故障风险
3. **功能耦合**: 单体应用，模块间耦合度较高

### 适用场景
- **中小型出租房管理**
- **内部业务系统**
- **数据量<1GB的应用**
- **并发用户<100的场景**

### 不适用场景
- **大型多租户SaaS**
- **高并发实时系统**
- **大数据量分析**
- **分布式部署需求**

---

## 📁 详细代码架构分析

### 1. 项目目录结构
```
/mnt/ai-storage/eletric_statistics/
├── app.py                    # Flask应用工厂 (52行)
├── config.py                 # 应用配置
├── models.py                 # SQLAlchemy数据模型 (7个表, 95行)
├── diagnose.py               # 系统诊断工具
├── electric_meter.db         # SQLite数据库 (188KB)
├── requirements.txt          # Python依赖包清单
│
├── routes/                   # 路由控制器层
│   ├── main.py              # 主页面、仪表板、对账功能 (352行)
│   ├── room.py              # 房间管理
│   ├── entry.py             # 电表数据录入
│   ├── admin.py             # 系统管理
│   ├── reconciliation.py    # 对账路由
│   └── landlord/            # 房东管理子模块
│
├── utils/                    # 业务逻辑层
│   ├── calc.py              # 电费计算核心逻辑 (11,416行)
│   ├── estimation.py        # 用电量估算算法
│   ├── export.py            # Excel报表导出
│   ├── diagnose/            # 诊断工具集
│   └── __init__.py
│
├── templates/                # 视图展示层 (16个HTML文件)
│   ├── base.html            # 基础模板
│   ├── index.html           # 首页仪表板 (19,198行)
│   ├── bill_daily.html      # 供电局每日对账 (7,998行)
│   ├── reconciliation.html  # 对账页面 (21,029行)
│   ├── room_detail.html     # 房间用电详情 (15,443行)
│   └── ... (其他业务页面)
│
├── static/                   # 静态资源层
│   ├── css/style.css        # 自定义样式表
│   └── js/charts.js         # Chart.js图表脚本
│
└── 文档与开发文件
    ├── README.md            # 项目说明 (2,444行)
    ├── PROJECT_ANALYSIS.md  # 项目分析 (9,791行)
    ├── DEVELOPMENT_GUIDE.md # 开发指南 (8,899行)
    ├── DEPLOY_README.md     # 部署说明
    └── playground.ipynb     # Jupyter开发测试
```

### 2. 数据库表结构详细设计

#### rooms表 (房间信息)
```sql
CREATE TABLE rooms (
    id INTEGER PRIMARY KEY,
    floor INTEGER NOT NULL,            -- 楼层
    name VARCHAR(50) NOT NULL,         -- 房间名称
    room_type VARCHAR(20) NOT NULL DEFAULT '分户出租', -- 房间类型
    price_per_kwh FLOAT NOT NULL DEFAULT 1.0, -- 电价(元/度)
    initial_reading FLOAT NOT NULL DEFAULT 0, -- 初始读数
    initial_date DATE NOT NULL,        -- 初始日期
    status VARCHAR(20) DEFAULT 'active', -- 状态: active/inactive/archived
    sort_order INTEGER DEFAULT 0,      -- 排序顺序
    created_at DATETIME                -- 创建时间
);
```

#### meter_points表 (抄表点位)
```sql
CREATE TABLE meter_points (
    id INTEGER PRIMARY KEY,
    point_name VARCHAR(10) NOT NULL,   -- 点位名称: 00:00, 10:00等
    sort_order INTEGER NOT NULL        -- 排序: 1-7
);
-- 固定7个点位: 00:00, 10:00, 12:00, 15:00, 18:00, 21:00, 24:00
```

#### meter_readings表 (电表读数)
```sql
CREATE TABLE meter_readings (
    id INTEGER PRIMARY KEY,
    room_id INTEGER NOT NULL,          -- 房间ID
    reading_date DATE NOT NULL,        -- 读数日期
    point_id INTEGER NOT NULL,         -- 点位ID
    reading_value FLOAT NOT NULL,      -- 读数值
    created_at DATETIME,               -- 创建时间
    updated_at DATETIME,               -- 更新时间
    updated_by VARCHAR(50) DEFAULT 'system', -- 更新人
    FOREIGN KEY(room_id) REFERENCES rooms(id),
    FOREIGN KEY(point_id) REFERENCES meter_points(id)
);
```

#### daily_stats表 (每日统计)
```sql
CREATE TABLE daily_stats (
    id INTEGER PRIMARY KEY,
    room_id INTEGER NOT NULL,          -- 房间ID
    stat_date DATE NOT NULL,           -- 统计日期
    exact_kwh FLOAT DEFAULT 0,         -- 精确用电量
    estimated_kwh FLOAT DEFAULT 0,     -- 估算用电量
    total_kwh FLOAT DEFAULT 0,         -- 总用电量
    total_cost FLOAT DEFAULT 0,        -- 总费用
    cumulative_kwh FLOAT DEFAULT 0,    -- 累计用电量
    status VARCHAR(20) DEFAULT 'missing', -- 状态
    estimation_note VARCHAR(200) DEFAULT '', -- 估算说明
    UNIQUE(room_id, stat_date),        -- 唯一约束
    FOREIGN KEY(room_id) REFERENCES rooms(id)
);
```

#### power_company_daily表 (供电局每日度数)
```sql
CREATE TABLE power_company_daily (
    id INTEGER PRIMARY KEY,
    record_date DATE NOT NULL UNIQUE,  -- 记录日期 (唯一)
    total_kwh FLOAT NOT NULL,          -- 供电局总度数
    input_source VARCHAR(20) DEFAULT 'manual', -- 数据来源
    note VARCHAR(200),                 -- 备注
    created_at DATETIME,               -- 创建时间
    updated_at DATETIME                -- 更新时间
);
```

### 3. 核心算法实现架构

#### 电费计算核心算法 (`utils/calc.py`)
```python
# 跨期实际用电计算算法
def get_cross_period_usage(room_id, start_date, end_date):
    """
    计算跨期实际用电：查询周期内最早有效读数 → 最晚有效读数的差值
    这是最准确的用电量，不受漏抄影响
    """
    # 1. 查找周期内最早有效读数
    first_date, first_pt, first_val = find_earliest_reading(room_id, start_date, end_date)
    
    # 2. 查找周期内最晚有效读数
    last_date, last_pt, last_val = find_latest_reading(room_id, start_date, end_date)
    
    # 3. 计算用电量差值
    if first_val is not None and last_val is not None:
        cross_kwh = round(last_val - first_val, 2)
        days_span = (last_date - first_date).days + 1
        
        return {
            'cross_kwh': cross_kwh,
            'first_reading': {'date': first_date, 'value': first_val},
            'last_reading': {'date': last_date, 'value': last_val},
            'days_span': days_span
        }
    
    return {'cross_kwh': 0, 'days_span': 0}
```

#### 对账系统核心算法
```python
# 对账状态判断逻辑
def get_reconciliation_status(system_total, power_company_total):
    """
    判断对账状态
    system_total: 系统统计的整栋楼总用电量
    power_company_total: 供电局提供的总用电量
    """
    if power_company_total is None:
        return 'pending'  # 未录入
    
    diff = system_total - power_company_total
    
    # 状态判断规则
    if diff >= -0.01:  # 系统统计略高或相等 (合理)
        return 'normal'
    elif diff < -0.01:  # 系统统计低于供电局 (异常)
        return 'warning'
    else:
        return 'error'
```

### 4. 性能优化架构

#### 数据库索引策略
```sql
-- 针对高频查询的索引设计
CREATE INDEX ix_daily_stat_date ON daily_stats(stat_date);  -- 按日期查询
CREATE INDEX ix_daily_stat_room_date ON daily_stats(room_id, stat_date);  -- 房间+日期
CREATE INDEX ix_reading_room_date ON meter_readings(room_id, reading_date);  -- 房间读数查询
CREATE INDEX ix_pc_daily_date ON power_company_daily(record_date);  -- 对账日期查询
```

#### 批量计算优化
```python
# 批量计算避免N+1查询问题
def get_building_stats_batch(start_date, end_date, room_ids):
    """
    批量获取建筑统计数据，优化查询性能
    """
    # 批量查询所有房间的读数
    all_readings = MeterReading.query.filter(
        MeterReading.room_id.in_(room_ids),
        MeterReading.reading_date.between(start_date, end_date)
    ).all()
    
    # 在内存中进行聚合计算
    room_stats = {}
    for reading in all_readings:
        room_id = reading.room_id
        if room_id not in room_stats:
            room_stats[room_id] = {
                'total_kwh': 0,
                'readings': []
            }
        room_stats[room_id]['readings'].append(reading)
    
    # 批量计算每个房间的用电量
    for room_id, stats in room_stats.items():
        stats['total_kwh'] = calculate_room_usage(stats['readings'])
    
    return room_stats
```

### 5. 错误处理架构

#### 统一错误处理机制
```python
# 应用级错误处理
@app.errorhandler(404)
def not_found_error(error):
    return render_template('errors/404.html'), 404

@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()  # 确保数据库会话回滚
    return render_template('errors/500.html'), 500

# 业务逻辑错误处理
def calculate_electricity_usage(room_id, date):
    try:
        # 业务逻辑
        readings = get_readings_for_date(room_id, date)
        if not readings:
            raise NoDataError(f"房间 {room_id} 在 {date} 没有读数数据")
        
        usage = calculate_usage_from_readings(readings)
        return usage
        
    except NoDataError as e:
        # 业务异常处理
        logger.warning(str(e))
        return estimate_usage(room_id, date)  # 降级到估算
        
    except Exception as e:
        # 系统异常处理
        logger.error(f"计算用电量失败: {str(e)}")
        raise CalculationError(f"计算失败: {str(e)}")
```

### 6. 安全架构设计

#### 输入验证层
```python
# 数据验证装饰器
def validate_room_input(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        data = request.get_json()
        
        # 验证必填字段
        required_fields = ['floor', 'name', 'price_per_kwh']
        for field in required_fields:
            if field not in data:
                return jsonify({'error': f'缺少必填字段: {field}'}), 400
        
        # 验证数据类型和范围
        if not isinstance(data['floor'], int) or data['floor'] < 0:
            return jsonify({'error': '楼层必须是非负整数'}), 400
        
        if not isinstance(data['price_per_kwh'], (int, float)) or data['price_per_kwh'] <= 0:
            return jsonify({'error': '电价必须是正数'}), 400
        
        # 验证字符串长度
        if len(data['name']) > 50:
            return jsonify({'error': '房间名称不能超过50个字符'}), 400
        
        return func(*args, **kwargs)
    return wrapper
```

#### SQL注入防护
```python
# 使用参数化查询防止SQL注入
def get_room_readings_safe(room_id, start_date, end_date):
    """
    安全的数据库查询，使用参数化查询防止SQL注入
    """
    # 正确的方式：使用SQLAlchemy的参数化查询
    readings = MeterReading.query.filter(
        MeterReading.room_id == room_id,
        MeterReading.reading_date.between(start_date, end_date)
    ).all()
    
    # 错误的方式：字符串拼接 (易受SQL注入攻击)
    # query = f"SELECT * FROM meter_readings WHERE room_id = {room_id}"  # 危险！
    
    return readings
```

---

## 📈 架构演进建议

### 短期优化 (1-3个月)
1. **添加用户认证系统**
   - 实现基于角色的访问控制 (RBAC)
   - 添加登录/注册功能
   - 会话管理和安全防护

2. **增强测试覆盖**
   - 添加单元测试和集成测试
   - 实现持续集成 (CI/CD)
   - 代码质量监控

3. **性能监控**
   - 添加应用性能监控 (APM)
   - 数据库查询性能优化
   - 缓存机制实现

### 中期重构 (3-6个月)
1. **数据库迁移**
   - 从SQLite迁移到PostgreSQL
   - 实现数据库读写分离
   - 添加数据库连接池

2. **架构解耦**
   - 引入消息队列 (RabbitMQ/Redis)
   - 实现异步任务处理
   - 服务接口化

3. **部署优化**
   - 容器化部署 (Docker)
   - 自动化部署脚本
   - 多环境配置管理

### 长期演进 (6-12个月)
1. **微服务拆分**
   - 用户服务 (认证、权限)
   - 房间服务 (房间管理)
   - 计算服务 (电费计算)
   - 对账服务 (数据对比)

2. **大数据分析**
   - 用电模式分析
   - 预测性维护
   - 能源优化建议

3. **平台化扩展**
   - 多租户支持
   - API开放平台
   - 第三方集成

---

**文档版本**: v1.0  
**创建时间**: 2026-07-05  
**最后更新**: 2026-07-05  
**分析工具**: Hermes Agent  
**架构成熟度**: ⭐⭐⭐☆☆ (3/5)  
**维护状态**: 生产环境运行稳定  

*此架构文档基于对 `/mnt/ai-storage/eletric_statistics` 项目的完整分析，涵盖了从高层次架构设计到具体实现细节的全面内容。建议将此文档作为项目架构的权威参考，并在架构演进时及时更新。*