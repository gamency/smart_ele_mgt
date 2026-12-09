# L1 卡:自建房分户用电管理系统 - 架构设计文档
- L0 ID: D10
- 原文:Doc/ARCHITECTURE_ANALYSIS.md(889 行)

## 章节结构
- 系统架构总览(分层架构)
- 架构组件详解(表现层 / 应用层 / 业务逻辑层 / 数据层)
- 数据流架构(核心数据流程 / 请求处理流程)
- 架构设计模式应用(工厂 / 仓储 / 策略 / 观察者)
- 配置与部署架构 / 架构质量属性分析
- 架构演进路线(v1.x / v2.x / v3.x)
- 架构决策记录 ADR-001~004
- 架构可视化(组件关系图 / 数据流图)/ 架构总结
- 详细代码架构分析(目录结构 / 表结构 / 核心算法 / 性能 / 错误处理 / 安全)
- 架构演进建议(短期 / 中期 / 长期)

## 关键内容
- 五层分层架构:表现层(Jinja2+Chart.js)→ 应用层(Flask Blueprint 路由)→ 业务逻辑层(utils/ 计算引擎)→ 数据访问层(SQLAlchemy models.py)→ 存储层(SQLite 7 表)。
- 应用工厂 create_app() 注册 5 个蓝图:main/room/entry/admin/reconciliation;URL 走 RESTful 风格(/rooms/<id>、/?period=month、动作路由 /rooms/<id>/recalculate)。
- 计算引擎四段式结构:数据访问接口层(get_readings_for_date 等)→ 核心算法层(跨期计算/日用电/电表更换)→ 统计聚合层(楼/楼层/周期)→ 对账系统层(compare_with_power_company/detect_anomalies)。
- 核心业务规则:跨期用电=周期内最早与最晚有效读数差值(不受漏抄影响);日统计按 7 个固定点位(00:00/10:00/12:00/15:00/18:00/21:00/24:00);缺失数据线性插值估算;对账=系统统计 vs 供电局数据。
- 三个状态机:房间 active→inactive→archived;抄表 missing→partial→complete;对账 pending→normal→warning→error。
- Room 为聚合根(值对象 floor/name/price_per_kwh,关联 readings/daily_stats/changes 1:N);7 张业务表 + 4 个高频索引(ix_daily_stat_date 等)。
- 对账状态判断:diff=系统-供电局,>= -0.01 为 normal,< -0.01 为 warning;供电局数据未录入为 pending。
- 四大设计模式:工厂(应用/会话)、仓储(RoomRepository)、策略(CrossPeriod/DailyEstimation 计算策略)、观察者(DataChangeNotifier→AuditLogObserver 写 change_logs)。
- 部署:单机 Nginx+Gunicorn(4 workers)+Flask+SQLite;容器化 Docker Compose(app+nginx+redis)。
- 错误处理:NoDataError 降级到估算,CancellationError 包装系统异常,404/500 统一错误页;性能优化靠批量查询消 N+1 + 内存聚合。
- 演进:v1 单体 SQLite → v2 容器化+PostgreSQL+Redis+异步队列 → v3 微服务(用户/房间/计算/对账四服务+API网关+消息队列)。

## 领域线索(供事件风暴用)
- 聚合候选:Room(房间/聚合根)、MeterReading(抄表读数)、DailyStat(日统计)、MeterChange(电表更换)、PowerCompanyDaily(供电局数据)、ChangeLog(审计)
- 事件候选:抄表录入完成、日统计生成、对账差异告警、电表更换
- 业务术语:跨期用电、漏抄、偷电、供电局对账、7 点位抄表、估算电量
- 状态机:对账状态机(pending/normal/warning/error)可直接映射为限界上下文内的聚合状态

## 关联文档
- ARCHITECTURE_OVERVIEW(D12):同主题速览版,本文是其展开详版。
- ARCHITECTURE_DECISIONS(D11):本文 ADR-001~004 在其中展开为完整记录。
- DATABASE_DESIGN(D14):本文表结构 DDL 与其互补。
