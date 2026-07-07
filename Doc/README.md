# 🏠 自建房分户用电管理系统 - 优化版

## 更新内容

### 1. 核心逻辑修复
- **bill 精确匹配**：优先匹配恰好等于查询区间的账单，避免错误匹配覆盖区间
- **7种对账场景**：完整覆盖 bill+daily 的所有组合情况
- **日期范围修复**：确保 custom 模式的 start/end 正确传递

### 2. 新增功能
- **区间账单历史总表** (`/reconciliation/bill_history`)
  - 展示所有录入过的时段、电量、时间、操作人、修改次数
  - 重叠区间红色高亮警告
  - 支持排序、筛选、查看变更日志

- **重叠区间自动检测**
  - 录入时自动检测与已有记录的重叠
  - 编辑时同样检测（排除自身）

- **变更日志系统**
  - 每次修改自动记录到 change_logs 表
  - 支持查看单条记录的完整修改历史

### 3. UI/UX 优化
- 全新现代化 CSS 设计系统
- 渐变色彩统计卡片
- 清晰的信息层级和状态指示
- 响应式布局适配移动端

## 部署步骤

```bash
# 1. 备份数据库
cp electric_meter.db electric_meter.db.backup.$(date +%Y%m%d)

# 2. 运行数据库迁移
python migrate_db.py

# 3. 替换文件（根据实际目录结构调整）
cp models.py models.py
cp utils/calc.py utils/calc.py
cp routes/main.py routes/main.py
cp routes/reconciliation.py routes/reconciliation.py
cp static/css/style.css static/css/style.css
cp templates/base.html templates/base.html
cp templates/index.html templates/index.html
cp templates/reconciliation.html templates/reconciliation.html
cp templates/room_detail.html templates/room_detail.html
cp templates/floor_stats.html templates/floor_stats.html
cp templates/bill_history.html templates/bill_history.html
cp templates/bill_input.html templates/bill_input.html

# 4. 重启应用
```

## 文件清单

| 文件 | 说明 |
|------|------|
| models.py | 数据模型（新增 updated_by, edit_count, updated_at） |
| utils/calc.py | 计算核心（修复 bill 匹配逻辑） |
| routes/main.py | 首页路由 |
| routes/reconciliation.py | 对账路由（新增历史记录、重叠检测） |
| static/css/style.css | 全新 UI 设计系统 |
| templates/base.html | 基础模板（新增账单历史导航） |
| templates/index.html | 首页（修复 url_for、7种场景） |
| templates/reconciliation.html | 对账中心 |
| templates/room_detail.html | 房间详情（修复变量名） |
| templates/floor_stats.html | 楼层统计 |
| templates/bill_history.html | **新增：区间账单历史总表** |
| templates/bill_input.html | **增强：支持编辑、重叠警告** |
| migrate_db.py | 数据库迁移脚本 |
