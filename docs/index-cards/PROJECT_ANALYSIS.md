# L1 卡:项目分析报告 - 自建房分户用电管理系统
- L0 ID: D20
- 原文:Doc/PROJECT_ANALYSIS.md(322 行)

## 章节结构
- 📋 项目概述
- 🗂️ 项目目录结构(最新状态)
- 🗄️ 数据库架构(7个表)
- 🔥 新增功能分析(2026-06-29更新)
- 🛠️ 技术架构详情
- 📊 业务逻辑流程
- 🎯 核心功能模块
- ⚠️ 架构评估与改进建议
- 📈 业务价值分析
- 🚀 部署与运行
- 📝 开发记录

## 关键内容
- 项目定位:自建房分户用电管理系统,Flask 3.1.2 + SQLAlchemy 2.0 + SQLite + Chart.js,生产运行中,数据库 188KB
- 目录:app.py 应用工厂、commands.py CLI、models.py 7表、routes/main.py(352行,含对账)、utils/calc.py 计算核心、templates 16个
- 数据库:核心表 rooms(9字段)/meter_points(7个抄表时间)/meter_readings(含审计 created_at/updated_at/updated_by);统计表 daily_stats(唯一约束 room_id+stat_date、新增 estimation_note)/meter_changes;对账表 power_company_daily(record_date 唯一索引)/power_company_bills(月度账单核对);审计表 change_logs(字段级旧值新值)
- 新增功能(2026-06-29):供电局每日对账(PowerCompanyDaily 模型、bill_daily.html、get_daily_compare、容差-0.01 判定正常/异常/未录入、Chart.js 双柱对比)、数据模型增强(estimation_note、唯一索引)、UI 优化(最近7天批量录入、实时对账状态)
- 技术栈:Flask/SQLAlchemy/openpyxl/Jinja2/Werkzeug/click/itsdangerous/python-dotenv;前端 HTML5+CSS3+Chart.js 3.x;配置 SQLite check_same_thread=False、NullPool 禁用连接池
- 业务流程:数据采集(供电局APP→power_company_daily;分户7点抄表→meter_readings;每日 exact+estimated→daily_stats;对账验证);电费计算(跨期 get_building_cross_usage×自定义电价→累计+Excel);对账监控四步
- 优势:模块化清晰、ORM 约束完整、实时监控价值高、可视化、审计完备
- 改进建议:提取 PowerCompanyReconciliation 服务类、密钥环境变量+多环境配置、补 tests/ 测试目录、索引/Redis缓存/批量事务、加用户认证+限流+XSS防护
- 业务价值:自动化对账减人工、漏抄偷电异常检测、审计追溯、报表决策支持;扩展场景:多栋楼宇、商业用电、能源管理集成、移动端
- 待办:单元测试、用户权限、移动端响应式、数据导出API、自动告警;健康度 4/5(生产就绪,建议增强测试与安全)

## 领域线索(供事件风暴用)
- 业务术语:分户抄表、供电局对账、漏抄/偷电、估算用电、电表更换、月度账单
- 聚合候选:Room、MeterReading、DailyStat、PowerCompanyDaily、PowerCompanyBill、ChangeLog
- 上下文候选:对账上下文(外部供电局数据防腐)、抄表录入上下文、账单上下文
- 事件候选:供电局度数录入、对账异常、估算数据生成
- 架构信号:建议提取对账服务类 → 未来服务化/防腐层线索

## 关联文档
- initialsystemdetail.md — 同一系统的功能与表结构速览,本报告更全(含对账单表)
- DEVELOPMENT_GUIDE.md — 本报告列出的改进项(测试/服务类)由该指南承载操作细节
- DEVELOPMENT_CHECKLIST.md — 出租 MVP 需与本系统集成(电费-租金关联),本报告是其集成对象
