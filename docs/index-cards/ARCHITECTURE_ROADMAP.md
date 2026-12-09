# L1 卡:自建房分户用电管理系统 - 架构演进路线图
- L0 ID: D13
- 原文:Doc/ARCHITECTURE_ROADMAP.md(424 行)

## 章节结构
- 路线图总览
- 演进目标
- 演进阶段详细规划
- 关键技术演进路径
- 业务价值演进
- 风险与应对
- 成功度量指标
- 关键里程碑
- 迭代开发策略
- 团队与资源
- 相关文档
- 联系与反馈

## 关键内容
- 四阶段演进:Phase1 基础架构(当前 v1.x,单体 Flask+SQLite+Jinja2 单机部署)→ Phase2 增强架构(2026 Q3-Q4)→ Phase3 高级架构(2027 Q1-Q2)→ Phase4 平台架构(2027 Q3+)。
- Phase2 技术升级:SQLite→PostgreSQL、加 Redis 缓存、Docker 容器化(Nginx+Gunicorn+Celery 异步队列)、Flask-Login 认证与角色权限、完善测试。
- Phase3 微服务拆分五个服务:user-service、room-service、calculation-service、reconciliation-service、analytics-service,配 API 网关 + RabbitMQ + InfluxDB 时序库。
- Phase4 愿景:多租户 SaaS、智能电表 IoT 对接、能源管理(能耗分析/碳排放)、API 开放平台、云原生。
- 技术演进路径:数据库 SQLite→PostgreSQL→混合存储→分布式(CockroachDB/TiDB);缓存无→Redis 单实例→集群→多级;部署单机→Docker→K8s→Serverless+Service Mesh;监控日志→Prometheus+Grafana→Jaeger→AIOps。
- 里程碑:2026 Q3 末完成认证系统、Q4 上线 v2.0;2027 Q1 末完成微服务设计、Q2 上线首个微服务、Q4 末 v4.0 平台版。
- 风险与应对:数据库迁移数据丢失(充分测试+备份)、微服务拆分复杂度(渐进式+熔断降级)、性能瓶颈(容量规划+弹性伸缩)、合规(加密+审计)。
- 成功度量:可用性>99.9%、页面<2s/API<200ms、覆盖率>80%、对账准确率>99%、每周可部署、故障恢复<30 分钟。
- 迭代策略:2 周一个迭代、持续集成部署、用户反馈驱动、技术债务看板;团队 1-2 人扩到 10+ 人。
- 文档状态:v1.0(2026-07-05),当前 Phase 1、正在规划 Phase 2,下一次评审 2026-10-01。

## 领域线索(供事件风暴用)
- 业务术语:电费计算、供电局对账、抄表读数、房间/电表配置、余额与账单、能源分析、预测性维护。
- 聚合候选:房间、电表(表计)、抄表读数、每日统计(DailyStat)、对账记录、用户/权限。
- 上下文候选:计费上下文(计算服务)、对账上下文(对账服务)、用户上下文、分析上下文;消息队列作为上下文间事件通道。
- 演进关键词:微服务、API 网关、多租户、智能电表 IoT、时序数据。

## 关联文档
- DATABASE_DESIGN.md:其"SQLite→PostgreSQL"迁移即本文 Phase 2 数据库演进的具体落地。
- DEPLOY_README.md:Phase 1 现状(单机 Flask+SQLite 部署)的实证,Phase 2 将容器化替代它。
- Design_V2.md:v2.x 功能扩展(水电房租)的具体设计,与本文 Phase 2"增强架构"方向一致。
