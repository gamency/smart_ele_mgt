# L1 卡:自建房分户用电管理系统 - 架构概览
- L0 ID: D12
- 原文:Doc/ARCHITECTURE_OVERVIEW.md(322 行)

## 章节结构
- 架构总览图(五层)
- 核心业务架构(数据采集 / 计算 / 对账)
- 数据库架构(核心数据表 / 关键索引)
- 核心数据流(抄表数据流 / 对账数据流)
- 关键技术选型(后端 / 前端 / 开发工具)
- 性能架构 / 安全架构 / 部署架构 / 扩展性架构 / 运维架构
- 架构质量评估(优势 / 局限 / 适用 / 不适用)
- 架构演进路线图(Phase 1-4)

## 关键内容
- 五层架构:表现层(Jinja2+Chart.js+Bootstrap)→ 应用层(蓝图:main/room/entry/admin/recon)→ 业务层(calc/estimation/export 计算引擎)→ 数据层(SQLAlchemy 7 模型)→ 存储层(SQLite electric_meter.db)。
- 三大业务管线:数据采集(供电局 APP→power_company_daily;分户抄表 7 时点→meter_readings)、计算(原始读数→跨期计算→日汇总,旁挂缺失估算/换表处理/异常检测)、对账(系统总和 vs 供电局→差额→状态判断→Chart.js 可视化+异常报警)。
- 7 张核心表:rooms(9字段)、meter_points(3)、meter_readings(8)、daily_stats(9)、meter_changes(7)、power_company_daily(7)、change_logs(8);4 个索引覆盖日期/房间+日期组合查询。
- 技术栈锁定:Flask 3.1.2 + SQLAlchemy 2.0.40 + SQLite 3.35+ + Jinja2 3.1.6 + openpyxl 3.1.5;前端 Chart.js 3.x 原生 JS;测试/代码质量工具标注"待添加"。
- 性能手段:批量查询消 N+1、高频字段索引、SQLAlchemy 连接池;热点缓存与异步任务均"待实现"。
- 安全现状仅三层(输入验证/参数化查询/Flask 会话),认证、RBAC、加密、审计均待增强——与 ADR-010"暂不做认证"一致。
- 部署:当前单机(Flask 开发服务器+SQLite);生产建议 Nginx+Gunicorn;容器化为单容器 Flask+SQLite。
- 扩展:垂直(SQLite→PostgreSQL、加 Redis)/ 水平(负载均衡、读写分离、微服务拆分)。
- 质量评估:优势=简单/快/部署易/全开源;局限=SQLite 并发、单点故障、单体耦合;适用=<1GB 数据、<100 并发中小出租房;不适用=多租户 SaaS、高并发、大数据。
- 四阶段演进:Phase1 单体 SQLite(当前)→ Phase2 容器化+PostgreSQL+Redis+认证 → Phase3 微服务+消息队列+大数据 → Phase4 多租户+开放 API+移动端。

## 领域线索(供事件风暴用)
- 聚合候选:Room、MeterReading、DailyStat、MeterChange、PowerCompanyDaily、ChangeLog(表即聚合雏形)
- 事件候选:每日总度数录入、分户抄表完成、跨期用电计算完成、对账状态变更(正常/异常/未录入)
- 业务术语:供电局对账、差额、漏抄估算、换表、异常报警、整栋楼统计
- 状态:对账三态(正常/异常/未录入)是事件风暴中天然的事件分类轴

## 关联文档
- ARCHITECTURE_ANALYSIS(D10):本文速览的展开详版,含算法与 DDL。
- ARCHITECTURE_DECISIONS(D11):本文技术选型背后的 10 条 ADR 依据。
- ARCHITECTURE_ROADMAP(D13):本文 Phase 1-4 路线图的独立展开。
