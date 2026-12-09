# L1 卡:自建房分户用电管理系统 - 架构决策记录 (ADR)
- L0 ID: D11
- 原文:Doc/ARCHITECTURE_DECISIONS.md(519 行)

## 章节结构
- 文档说明 / ADR模板
- ADR-001:选择Flask作为Web框架
- ADR-002:选择SQLite作为数据库
- ADR-003:采用分层架构设计
- ADR-004:使用服务端渲染而非前端框架
- ADR-005:实现供电局对账系统
- ADR-006:选择Chart.js作为图表库
- ADR-007:实现数据审计日志
- ADR-008:采用应用工厂模式
- ADR-009:使用蓝图组织路由
- ADR-010:暂不实现用户认证系统
- 决策状态汇总 / 如何添加新ADR / 决策评审流程

## 关键内容
- ADR-001 Flask(accepted,2026-06-20):背景=轻量 Web 应用;理由=项目小/灵活/团队熟/蓝图模块化/资源省;后果=需自组装 ORM 与表单验证、无 admin 后台。
- ADR-002 SQLite(accepted):背景=单机低并发;理由=单文件零配置/数据<1GB/备份简单;后果=写并发仅 1 连接、不适合高并发。
- ADR-003 分层架构(accepted):对比六边形/清洁架构后选经典分层;分层=表现/应用/业务(utils)/数据(models,config)/存储(db);后果=职责分离清晰但层间可能耦合。
- ADR-004 服务端渲染 Jinja2(accepted):对比 Vue/React/前后端分离;理由=业务重服务端计算/技术栈统一/SEO;后果=交互性有限、前后端耦合。
- ADR-005 供电局对账系统(accepted,2026-06-29):背景=防漏抄偷电、验数据准确性;决策=自动对账(对比不实现/手动 Excel);实现=PowerCompanyDaily 模型+对账路由+对比算法+Chart.js;后果=提可信度但增复杂度与录入工作量。
- ADR-006 Chart.js(accepted):对比 ECharts/D3;理由=轻量/API 简单/响应式/兼容好;后果=定制能力有限。
- ADR-007 数据审计日志(accepted,2026-06-25):决策=完整审计(非简单日志);实现=ChangeLog 模型+审计装饰器/中间件;后果=可追溯但增存储与写入开销。
- ADR-008 应用工厂模式(accepted):create_app() 工厂函数;理由=测试友好/多环境配置/延迟初始化/Flask 官方推荐;后果=略增复杂度。
- ADR-009 蓝图组织路由(accepted):routes/ 下 main/room/entry/admin/reconciliation 五蓝图;理由=模块化/并行开发/URL 前缀便于版本管理。
- ADR-010 暂不实现用户认证(proposed,2026-07-05):理由=内部系统/优先级/快上线;后果=安全性低、无法分权限;未来 v2.0 评估 Flask-Login 与 RBAC。
- 评审流程六阶段:提案→讨论→决策→记录→执行→回顾;新增 ADR 复制模板走技术委员会评审。

## 领域线索(供事件风暴用)
- 决策驱动的能力边界:对账系统、审计日志是明确纳入的上下文;用户认证被明确推迟(v2.0)
- 术语:ADR、accepted/proposed/superseded 状态机、技术委员会评审
- 上下文候选:对账上下文、审计上下文(由 ADR-005/007 直接支撑,可作事件风暴种子)

## 关联文档
- ARCHITECTURE_ANALYSIS(D10):ADR-001~004 在其中的落地架构图与代码。
- ARCHITECTURE_OVERVIEW(D12):这些决策的架构速览表达。
- DEPLOY_README(D15)/DATABASE_DESIGN(D14):ADR-005 对账决策的部署与表设计配套。
