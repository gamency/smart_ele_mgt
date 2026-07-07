# 🛠️ 开发与维护指南

## 开发环境设置

### 1. 环境准备
```bash
# 创建虚拟环境
python -m venv venv
source venv/bin/activate  # Linux/Mac
# 或 venv\Scripts\activate  # Windows

# 安装开发依赖
pip install -r requirements.txt
pip install pytest pytest-cov black flake8
```

### 2. 代码规范
```bash
# 代码格式化
black .

# 代码检查
flake8 --max-line-length=120 --ignore=E203,W503

# 类型检查 (可选)
mypy --ignore-missing-imports .
```

### 3. 测试运行
```bash
# 运行所有测试
pytest

# 运行特定测试
pytest tests/test_calculations.py -v

# 生成覆盖率报告
pytest --cov=. --cov-report=html
```

## 🔧 核心模块详解

### 1. 计算引擎 (`utils/calc.py`)

#### 主要函数
```python
def get_building_cross_usage(start_date, end_date):
    """计算整栋楼跨期实际用电量"""
    # 核心算法：处理电表更换、数据缺失
    pass

def get_building_daily_total(date):
    """获取整栋楼日总用电量"""
    # 用于对账系统
    pass

def recalculate_from_date(room_id, from_date):
    """从指定日期重新计算房间用电"""
    # CLI命令调用
    pass
```

#### 计算规则
- **精确计算**: 有完整抄表数据时
- **估算规则**: 缺失数据时基于历史模式
- **电表更换**: 处理新旧表读数衔接
- **跨期计算**: 支持任意时间段统计

### 2. 对账系统 (`routes/main.py`)

#### 对账流程
```python
def get_daily_compare(days=7):
    """获取最近N天对账数据"""
    # 1. 获取系统统计
    system_kwh = get_building_daily_total(date)
    
    # 2. 查询供电局数据
    power_data = PowerCompanyDaily.query.filter_by(record_date=date).first()
    
    # 3. 计算差额和状态
    if power_data:
        diff = system_kwh - power_data.total_kwh
        status = 'normal' if diff >= -0.01 else 'danger'
```

#### 状态定义
- `normal`: 系统统计 ≥ 供电局数据 (含公共用电)
- `danger`: 系统统计 < 供电局数据 (异常)
- `missing`: 供电局数据未录入

### 3. 数据模型 (`models.py`)

#### 新增字段说明
```python
class DailyStat(db.Model):
    # ... 原有字段
    estimation_note = db.Column(db.String(200), default='')
    # 新增：估算说明，记录估算原因

class PowerCompanyDaily(db.Model):
    """供电局每日度数表"""
    record_date = db.Column(db.Date, nullable=False, index=True, unique=True)
    total_kwh = db.Column(db.Float, nullable=False)
    # 唯一索引确保每日数据唯一
```

## 🧪 测试策略

### 1. 单元测试
```python
# tests/test_calculations.py
def test_get_building_daily_total():
    """测试整栋楼日总用电计算"""
    date = datetime(2026, 6, 1).date()
    result = get_building_daily_total(date)
    assert isinstance(result, float)
    assert result >= 0

def test_daily_compare_logic():
    """测试对账逻辑"""
    # 正常情况测试
    # 异常情况测试
    # 边界情况测试
```

### 2. 集成测试
```python
# tests/test_integration.py
def test_complete_workflow():
    """完整业务流程测试"""
    # 1. 创建房间
    # 2. 录入抄表数据
    # 3. 录入供电局数据
    # 4. 验证对账结果
    # 5. 导出报表
```

### 3. 性能测试
```bash
# 数据库查询性能
time sqlite3 electric_meter.db "SELECT * FROM daily_stats LIMIT 1000;"

# API响应时间
ab -n 1000 -c 10 http://localhost:5000/
```

## 🔄 数据库迁移

### 1. 添加新字段
```python
# models.py 中添加字段后
# 1. 生成迁移脚本
flask db migrate -m "add estimation_note field"

# 2. 应用迁移
flask db upgrade

# 3. 验证迁移
sqlite3 electric_meter.db ".schema daily_stats"
```

### 2. 数据迁移脚本
```python
# migration_scripts/fill_estimation_notes.py
def migrate_estimation_notes():
    """为历史数据填充估算说明"""
    from models import db, DailyStat
    from datetime import date
    
    stats = DailyStat.query.filter(
        DailyStat.estimated_kwh > 0,
        DailyStat.estimation_note == ''
    ).all()
    
    for stat in stats:
        stat.estimation_note = f"基于{stat.stat_date}前后数据估算"
    
    db.session.commit()
```

## 📊 监控指标

### 1. 业务指标
```python
# 监控对账成功率
success_rate = (正常对账数 / 总对账数) * 100

# 数据完整性
completion_rate = (完整抄表天数 / 总天数) * 100

# 异常检测
anomaly_rate = (异常天数 / 总天数) * 100
```

### 2. 系统指标
- 数据库连接数
- API响应时间 (P95 < 500ms)
- 内存使用率 (< 80%)
- 磁盘空间 (> 1GB可用)

### 3. 日志监控
```python
import logging

# 配置结构化日志
logging.basicConfig(
    format='%(asctime)s %(levelname)s %(name)s %(message)s',
    level=logging.INFO
)

# 关键操作日志
logger.info(f"对账完成: {date}, 状态: {status}, 差额: {diff}")
logger.warning(f"对账异常: {date}, 系统: {system}, 供电局: {power}")
```

## 🚨 故障处理

### 1. 常见故障

#### 对账数据不一致
```bash
# 诊断步骤
1. 检查供电局数据录入时间
2. 验证各房间抄表完整性
3. 检查电表更换记录
4. 查看估算数据比例

# 修复命令
flask recalc --room-id=ALL --from-date=2026-06-01
```

#### 数据库性能问题
```sql
-- 优化查询
EXPLAIN QUERY PLAN SELECT * FROM daily_stats WHERE room_id = ?;

-- 添加索引
CREATE INDEX idx_daily_stats_room_date ON daily_stats(room_id, stat_date);
```

### 2. 紧急恢复
```bash
# 数据库备份恢复
cp electric_meter.db electric_meter.db.backup
sqlite3 electric_meter.db.backup ".restore electric_meter.db"

# 应用回滚
git checkout v1.1.0
pip install -r requirements.txt
flask db upgrade
```

## 🔧 维护任务

### 每日任务
```bash
# 1. 检查对账状态
curl http://localhost:5000/api/health

# 2. 备份数据库
sqlite3 electric_meter.db ".backup backup_$(date +%Y%m%d).db"

# 3. 清理临时文件
find /tmp -name "electric_meter_*" -mtime +7 -delete
```

### 每周任务
```bash
# 1. 生成周报表
python scripts/generate_weekly_report.py

# 2. 优化数据库
sqlite3 electric_meter.db "VACUUM; ANALYZE;"

# 3. 检查日志文件
logrotate /etc/logrotate.d/electric-meter
```

### 每月任务
```bash
# 1. 月度账单生成
python scripts/generate_monthly_bill.py

# 2. 数据归档
python scripts/archive_old_data.py --months=3

# 3. 系统更新检查
pip list --outdated
```

## 📈 性能优化

### 1. 数据库优化
```sql
-- 关键索引
CREATE INDEX idx_readings_room_date ON meter_readings(room_id, reading_date);
CREATE INDEX idx_stats_room_date ON daily_stats(room_id, stat_date);
CREATE INDEX idx_power_daily_date ON power_company_daily(record_date);

-- 查询优化
-- 使用覆盖索引
-- 避免 SELECT *
-- 合理使用 JOIN
```

### 2. 应用优化
```python
# 使用连接池 (生产环境)
SQLALCHEMY_ENGINE_OPTIONS = {
    'pool_size': 10,
    'max_overflow': 20,
    'pool_recycle': 3600
}

# 启用缓存
from flask_caching import Cache
cache = Cache(app, config={'CACHE_TYPE': 'simple'})

@cache.memoize(timeout=300)
def get_daily_stats(date):
    """缓存每日统计"""
    pass
```

### 3. 前端优化
```javascript
// 懒加载图表
if (document.getElementById('dailyCompareChart')) {
    // 仅当元素可见时加载
}

// 数据分页
const pageSize = 50;
let currentPage = 1;
```

## 🔍 调试技巧

### 1. Python调试
```python
import pdb

def complex_calculation():
    # 设置断点
    pdb.set_trace()
    result = some_complex_logic()
    return result

# 或使用IPython
from IPython import embed
embed()  # 进入交互式调试
```

### 2. SQL调试
```python
# 启用SQL日志
import logging
logging.basicConfig()
logging.getLogger('sqlalchemy.engine').setLevel(logging.INFO)

# 或使用Flask-SQLAlchemy事件
from sqlalchemy import event
from sqlalchemy.engine import Engine

@event.listens_for(Engine, "before_cursor_execute")
def before_cursor_execute(conn, cursor, statement, parameters, context, executemany):
    print(f"SQL: {statement}")
```

### 3. 前端调试
```javascript
// 控制台日志
console.log('对账数据:', dailyCompare);

// 性能监控
console.time('chartRender');
renderChart(data);
console.timeEnd('chartRender');
```

## 📚 学习资源

### 核心技术
- [Flask官方文档](https://flask.palletsprojects.com/)
- [SQLAlchemy文档](https://docs.sqlalchemy.org/)
- [Chart.js文档](https://www.chartjs.org/docs/)

### 最佳实践
- [12 Factor App](https://12factor.net/)
- [REST API设计](https://restfulapi.net/)
- [数据库设计规范](https://www.sqlstyle.guide/)

### 监控工具
- [Prometheus](https://prometheus.io/) - 指标监控
- [Grafana](https://grafana.com/) - 数据可视化
- [Sentry](https://sentry.io/) - 错误跟踪

---

**维护团队**: 内部开发组  
**更新频率**: 每月至少一次  
**支持窗口**: 工作日 9:00-18:00  
**紧急联系人**: 系统管理员