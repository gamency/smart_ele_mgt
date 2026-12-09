# L1 卡:自建房分户用电管理系统 - 专业版
- L0 ID: D22
- 原文:Doc/README_PROFESSIONAL.md(471 行)

## 章节结构
- 项目概述 / 系统特色(核心亮点、业务场景覆盖)
- 系统架构(技术栈、项目结构)
- 数据库设计(13 个核心表、关键字段说明)
- 快速部署(环境要求、一键安装、高级配置)
- 核心功能详解(智能抄表、对账核销、重叠区间检测、变更追溯)
- 数据分析功能(统计维度、可视化图表)
- 权限管理(用户角色、权限控制)
- 测试策略 / 数据迁移 / 性能优化 / 故障排除 / 维护指南
- 未来规划(短期/中期/长期) / 文档资源 / 贡献指南 / 技术支持 / 许可证 / 致谢

## 关键内容
- 双模式数据采集:手动录入 + AI 智能识别(OCR 拍照抄表),流程为 拍照→上传→OCR→人工复核→入库。
- 七种对账场景覆盖供电局账单与分户数据匹配:完整/账单超范围/数据超范围/账单在前/数据在前/账单在后/数据在后。
- 重叠区间检测 SQL:period_start<=new_end 且 period_end>=new_start 即判重叠。
- 变更追溯:记录修改时间、操作人、修改前后值、修改原因、IP。
- 13 个核心表分组:基础配置(rooms/meter_points)、数据记录(meter_readings/daily_stats/power_company_bills/power_company_daily)、智能抄表(smart_readings/system_config)、审计追溯(meter_changes/change_logs)。
- 智能抄表增强字段:source(manual/ai)、photo_path、confidence、batch_id、model_type(ocr/llm)、input_tokens。
- 技术栈:Flask 3.1.2 + SQLAlchemy 2.0.40 + SQLite 3.35+(可迁 PostgreSQL)+ Chart.js。
- 权限:管理员/操作员/查看员/审计员四角色,基于角色装饰器访问控制(403)。
- 性能:索引(meter_readings_date/daily_stats_date/bills_period)、Redis 缓存热点、分页查询。
- 未来规划:短期移动端+小程序,中期多租户 SaaS+支付,长期物联网+区块链存证。

## 领域线索(供事件风暴用)
- 聚合候选:MeterReading、PowerCompanyBill、PowerCompanyDaily、DailyStat、ChangeLog、SmartReading、Room、MeterPoint
- 业务术语:抄表点位、供电局账单、对账核销、变更追溯、OCR 置信度、同步批次
- 事件候选:ReadingEntered、BillSynced、OverlapWarned、DataChanged、OCRCompleted
- 上下文候选:抄表上下文、对账核销上下文、审计上下文、权限上下文、运维监控上下文

## 关联文档
- 与 D21(优化版更新说明)互补:本文全景,D21 为更新增量;与 D23 抄表助手设计、D24 集成终版构成完整基线。
