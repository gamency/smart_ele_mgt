# L1 卡:房东出租房管理系统 - Design_V2 整体设计
- L0 ID: D16
- 原文:Doc/Design_V2.md(399 行)

## 章节结构
- 一、整体架构设计
- 二、数据库设计
- 三、功能设计
- 四、实施路线图

## 关键内容
- 四大设计原则:最小改动(现有电费功能完全不动)、最大复用(抄表/对账/统计抽象为公共模块)、渐进扩展(先水电→再房租→公共支出→财务对账)、数据隔离(用 resource_type 区分资源类型)。
- 分层架构:展示层(Web+App)→业务逻辑层(表计/读数/对账/账单/统计服务)→DAO 层→SQLite/PostgreSQL。
- 模块复用度:电费完全保留作参考实现;水费高复用(智能抄表/对账复用电费结构,仅月度无日度);房租、财务对账(应收vs实收缺口分析)、公共支出全新。
- 现有表最小改动:rooms 加 cost_owner(租客/房东/公共)、meter_readings 加 resource_type+meter_id、daily_stats 加 resource_type。
- 水电新表:resource_types 字典(电/冷水/热水)、meters 统一表计管理、meter_replacements 换表记录、external_bills 统一外部账单(供电局/自来水公司)。
- 房租新表(以房间为中心):tenancy_records 租约(进行中 end_date=NULL)、rent_bills 应收账单(每月自动生成,含房租+电费+水费+公共分摊+其他,状态 pending/partial/paid/waived)、payment_records 实收、deposit_records 押金(active/refunded/partial)。
- 公共支出新表:public_expenses(电梯维保/网络/公共水电/其他)、repair_expenses(费用承担 landlord/tenant)。
- 核心业务规则:月中起租首月按天折算;每月1号自动生成 active 租约应收账单;抄表自动算用量(当前-上次);收款由房东确认;退租自动结算抵扣押金;换表记录新旧表读数;读数为空标"待抄表"不生成账单;逾期超7天自动标红。
- 实施路线 9 阶段约 14 天:数据库迁移→水表抄表→租约CRUD→应收账单生成→实收+缺口分析→公共支出→水费对账→综合首页→财务对账总览(核心页面)。

## 领域线索(供事件风暴用)
- 业务术语:资源类型(电/冷水/热水)、表计、抄表读数、租约、应收账单、实收记录、押金、财务对账缺口、公共支出分摊、逾期催收、退租结算。
- 聚合候选:表计(Meter)、租约(Tenancy)、应收账单(RentBill)、实收记录(PaymentRecord)、押金(Deposit)、公共支出。
- 上下文候选:计费上下文(水电,resource_type 多态)、租金上下文(租约+账单+收款)、财务对账上下文(应收vs实收缺口)、公共支出上下文(分摊规则)。
- 事件候选:租约创建/结束、每月账单自动生成、抄表读数录入、收款确认、换表、退租结算、逾期标记。

## 关联文档
- DATABASE_DESIGN.md:同为出租管理 schema 但以房屋为中心(houses/contracts/transactions),与本文房间中心模型需做取舍决策。
- DEPLOY_README.md:本文复用其 routes/reconciliation.py 做水费对账(简化版),复用 smart_meter/llm_client/ocr 抄表链路。
- ARCHITECTURE_ROADMAP.md:本文功能范围对应其 Phase 2"增强架构"的 v2.x 演进方向。
