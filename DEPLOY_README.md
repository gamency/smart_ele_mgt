# 供电局逐日对账系统 - 部署说明

## 一、文件清单

### 替换现有文件
| 文件 | 路径 | 说明 |
|------|------|------|
| models.py | 项目根目录/models.py | 新增 PowerCompanyDaily 表 |
| calc.py | 项目根目录/utils/calc.py | 修复 exact_kwh 计算逻辑 |
| app.py | 项目根目录/app.py | 注册 reconciliation 蓝图 |

### 新增文件
| 文件 | 路径 | 说明 |
|------|------|------|
| reconciliation.py | 项目根目录/routes/reconciliation.py | 对账路由模块 |
| reconciliation.html | 项目根目录/templates/reconciliation.html | 对账中心页面 |
| reconciliation_input.html | 项目根目录/templates/reconciliation_input.html | 单日录入 |
| reconciliation_batch.html | 项目根目录/templates/reconciliation_batch.html | 批量录入 |
| recalculate_history.py | 项目根目录/recalculate_history.py | 历史数据重算脚本 |

### 需要手动修改
| 文件 | 修改内容 |
|------|---------|
| base.html | 导航栏添加 `<a href="{{ url_for('reconciliation.index') }}">🔌 供电局对账</a>` |
| main.py | 首页对账卡片改为引导到对账中心 |

## 二、部署步骤

### 步骤1：备份数据库
```bash
cp electric_meter.db electric_meter.db.bak.$(date +%Y%m%d)
```

### 步骤2：替换/新增文件
将上述文件复制到对应位置。

### 步骤3：数据库迁移
由于新增了 `power_company_daily` 表，需要：

**方式A：删除重建（开发环境，会丢失数据）**
```bash
rm electric_meter.db
python app.py
```

**方式B：使用 Flask-Migrate（推荐，保留数据）**
```bash
pip install Flask-Migrate
# 在 app.py 中添加 Migrate
flask db init
flask db migrate -m "add power_company_daily table"
flask db upgrade
```

### 步骤4：重新计算历史数据
```bash
python recalculate_history.py
```

这会遍历所有房间，从 initial_date 开始重新计算 DailyStat，修复 exact_kwh 值。

### 步骤5：启动服务
```bash
python app.py
```

## 三、使用流程

### 方案C：两个入口并存

| 功能 | 入口 | 数据表 | 用途 |
|------|------|--------|------|
| 录入供电局账单 | 首页 → 录入供电局账单 | PowerCompanyBill | 月度总账单备份 |
| 供电局逐日对账 | 导航栏 → 🔌 供电局对账 | PowerCompanyDaily | 精确逐日比对 |

### 对账中心使用
1. 点击导航栏 "🔌 供电局对账"
2. 选择时间范围（今日/本周/本月/上月/自定义）
3. 点击 "➕ 单日录入" 或 "📋 批量录入" 录入供电局数据
4. 系统自动比对，显示：
   - 蓝色线 = 供电局数据
   - 绿色线 = 系统精确读数（真实电表走字）
   - 灰色虚线 = 系统含估算（参考）
   - 红色背景 = 偏差异常

## 四、核心修复说明

### exact_kwh 修复前
- 只有"连续点位"才算 exact
- 跳点合并（如 00:00→24:00 缺中间5个点）算 estimated
- 结果：exact_kwh = 0，estimated_kwh = 真实值

### exact_kwh 修复后
- 只要有2个及以上读数，读数差就是精确的
- 跳点合并只是标注缺失点位，但差值仍是真实电表走字
- 结果：exact_kwh = 真实值，estimated_kwh = 0（除非完全漏抄）

## 五、验证

重新计算后，查询数据应显示：
```python
from app import app
from models import DailyStat

with app.app_context():
    stats = DailyStat.query.filter(DailyStat.stat_date=='2026-06-29').all()
    for s in stats:
        print(f"Room {s.room_id}: exact={s.exact_kwh}, total={s.total_kwh}, estimated={s.estimated_kwh}")
```

预期结果：
- `exact_kwh` ≈ `total_kwh`（有读数时）
- `estimated_kwh` = 0（除非单点或漏抄）
