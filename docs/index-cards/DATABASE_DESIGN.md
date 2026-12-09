# L1 卡:房屋出租管理系统 - 数据库设计文档
- L0 ID: D14
- 原文:Doc/DATABASE_DESIGN.md(712 行)

## 章节结构
- 数据库架构总览
- 房屋表 (houses)
- 租客表 (tenants)
- 合同表 (contracts)
- 交易表 (transactions)
- 维修表 (repairs)
- 提醒表 (reminders)
- 系统设置表 (settings)
- 与现有电费系统集成
- 数据迁移计划
- 性能优化建议
- 报表查询示例
- 数据安全建议

## 关键内容
- 在现有 electric_meter.db(rooms/meter_points/meter_readings/daily_stats/power_company_daily 等)之上扩展 7 张出租表:houses、tenants、contracts、transactions、repairs、reminders、settings。
- houses:code 唯一编号、地址/面积/房型/装修、base_rent+deposit_months+management_fee+utilities_included、status(空闲/已租/维修中/装修中/停租)、facilities JSON。
- tenants:手机号唯一、身份证号加密存储+正反面照、紧急联系人、工作单位、信用评分 1-5、缴费及时性 0-1。
- contracts:contract_no 自动生成(HT+日期)、house_id/tenant_id 级联外键、租期+月租金+押金+交租日+支付方式、年租金递增率、水电承担方、状态(生效中/已到期/已终止/违约)。
- transactions:transaction_no(TR+日期)、合同/房屋/租客三外键(房屋租客冗余便于查询)、type=租金/押金/维修/其他、金额正负代表收支、待支付/已支付/逾期/取消、逾期天数+滞纳金。
- repairs:报修人(房东/租客)、优先级、状态机(待处理/处理中/已完成/已取消)、维修师傅(自修/外包)、预估/实际费用、费用承担方、满意度评价;合同/租客外键 ON DELETE SET NULL。
- reminders 多态表(target_type+target_id 指向合同/交易/维修,触发日期+提前天数,待发送→已读→已处理,系统/微信/短信/邮件发送);settings 为 KV 表,预置通知(租金提前3天、合同提前30天、逾期第1/3/7天)与财务设置(滞纳金率5%、最低10元、押金1个月)。
- 与电费系统集成:rooms 表加 house_id/contract_id/tenant_id;电费作为 type='电费' 的交易;提供按租客统一查询租金+电费的 UNION 视图。
- 迁移三阶段(建表→数据迁移→验证查询);性能(高频索引、按月视图、3 年归档);安全(HMAC-SHA256 加密+脱敏、每日备份留30天、change_logs 审计);规模 1000 房屋/5000 租客/10 万交易。

## 领域线索(供事件风暴用)
- 业务术语:房屋出租、租约合同、租金/押金/电费交易、维修工单、滞纳金、空置率、信用评分、缴费及时性。
- 聚合候选:房屋(House)、租客(Tenant)、合同(Contract)、交易(Transaction)、维修工单(Repair)、提醒(Reminder)。
- 上下文候选:租赁上下文(合同+房屋+租客)、财务上下文(交易+滞纳金)、维修上下文(工单+评价)、通知上下文(提醒多态派发)。
- 事件候选:合同签订/到期/终止、租金逾期、维修完成、退租结算。

## 关联文档
- Design_V2.md:另一套以房间为中心的出租数据模型(tenancy_records/rent_bills),与本文房屋中心模型存在 schema 冲突,需决策取舍。
- DEPLOY_README.md:共用 electric_meter.db 及其电费表结构(rooms/daily_stats 等)。
- ARCHITECTURE_ROADMAP.md:本文 SQLite 方案对应其 Phase 1,Phase 2 需迁 PostgreSQL。
