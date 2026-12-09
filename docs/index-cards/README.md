# L1 卡:自建房分户用电管理系统 - 优化版
- L0 ID: D21
- 原文:Doc/README.md(72 行)

## 章节结构
- 更新内容
  - 1. 核心逻辑修复
  - 2. 新增功能
  - 3. UI/UX 优化
- 部署步骤
- 文件清单

## 关键内容
- bill 精确匹配修复:优先匹配恰好等于查询区间的账单,避免错误匹配覆盖区间;日期范围确保 custom 模式 start/end 正确传递。
- 七种对账场景完整覆盖 bill+daily 组合(完整/账单超范围/数据超范围/账单在前/数据在前/账单在后/数据在后)。
- 新增区间账单历史总表 `/reconciliation/bill_history`:记录时段、电量、时间、操作人、修改次数,重叠区间红色高亮,支持排序筛选与变更日志。
- 重叠区间自动检测:录入时自动检测与已有记录时间重叠,编辑时排除自身再检测。
- 变更日志系统:每次修改自动写入 change_logs 表,可查看单条记录完整修改历史。
- UI/UX:全新现代化 CSS 设计系统、渐变统计卡片、清晰状态指示、响应式适配移动端。
- 部署:备份 db → `migrate_db.py` → 替换 models/utils/routes/templates → 重启。
- 文件清单:models.py 新增 updated_by/edit_count/updated_at 字段;utils/calc.py 修复 bill 匹配;新增 bill_history.html、bill_input.html 增强。

## 领域线索(供事件风暴用)
- 聚合候选:Bill(区间账单)、BillHistoryRecord、ChangeLog、MeterReading
- 业务术语:对账场景、区间账单、重叠区间、变更日志、供电局账单(bill/daily)
- 事件候选:BillEntered、BillEdited、OverlapDetected、ChangeLogged
- 上下文候选:对账核销上下文、账单管理上下文、审计上下文

## 关联文档
- 与 D22(专业版)同系统,D22 是其全景版,本文是更新增量说明。
