# L1 卡:Agent-Centric实现方案 - 详细设计与代码框架
- L0 ID: D06
- 原文:Doc/AGENT_IMPLEMENTATION_DETAILS.md(2228 行)

## 章节结构
- 🏗️ Agent平台核心实现(Agent基类/需求Agent/开发Agent/协调器/工具示例)
- 🚀 启动与运行(启动脚本/Docker/部署配置)
- 📊 监控与日志(监控配置/日志配置)
- 🎯 测试与验证(单元测试/集成测试)
- 🔄 持续改进循环(反馈收集/性能优化)

## 关键内容
- BaseAgent 抽象基类契约：统一持有 id/name/type/config/capabilities/tools/knowledge_base/memory/communication/learning_system/state；生命周期方法 receive_message(验证→处理→记内存→错误进学习系统)、process_task(预处理→执行→后处理→学习)，子类只实现 _process_message/_execute_task 等抽象钩子。
- 消息契约：必填字段 id/sender/receiver/type/content；发送返回 message_id；错误响应统一带 success/error/agent/timestamp，任务错误额外带 suggested_action(按 timeout/memory/permission 给建议)。
- RequirementsAgent 默认配置：domain=rental_management、prioritization_method=value_effort_matrix；能力含 analyze/extract/categorize/prioritize/estimate/generate/validate/trace；知识载入 rental_domain 核心实体(house/tenant/contract/payment/repair)与业务规则(租金月收、押金 1-2 月、到期前 30 天提醒、维修 24h)。
- 需求模式库：functional/non_functional/constraint 三类正则模式(如"系统应该能够(.+)""必须符合(.+)标准")驱动需求抽取；需求来源支持 text/conversation/existing_system 三类。
- DevelopmentAgent 默认配置：python+javascript、flask+react；质量标准 test_coverage=0.8、documentation=0.7；知识含架构模式(分层/微服务/事件驱动/CQRS)与 feature/bug_fix/refactoring 开发流程。
- AgentCoordinator 契约：register/unregister_agent + AgentRegistry；create_workflow 生成 WF-时间戳 工作流(状态 created→running→completed/failed/error)；步骤类型 agent_task/condition/parallel/human_approval，失败即中断；main.py 演示 orchestrate_development 端到端编排。
- CodeGeneratorTool 三种策略：template_based(Flask 路由/SQLAlchemy 模型/React 组件模板，占位符填充)/pattern_based(设计模式识别)/ai_assisted(AI 服务生成+校验优化)。
- 部署栈：Dockerfile(python:3.9-slim, AGENT_COORDINATION_MODE=centralized) + docker-compose(agent-platform + postgres:13 + redis + nginx，端口 8000/80，agents/workflows/logs 挂载卷)。
- 监控：Prometheus Counter/Histogram/Gauge 采集 agent_tasks_total/duration/errors/memory；持续改进靠 FeedbackCollector(收集→分析→按 agent_capability/workflow_optimization/knowledge_update 三类触发改进)与 PerformanceOptimizer(瓶颈识别→优化→度量)。
- 测试策略：pytest+pytest.mark.asyncio；单元测试覆盖 Agent 初始化/需求分析/文档生成，集成测试验证注册→建工作流→执行全链路。

## 领域线索(供事件风暴用)
- 聚合候选：Requirement(REQ-xxx, type/priority/acceptance_criteria)、Agent 注册记录、Workflow 实例、Feedback 记录、Performance 指标。
- 业务术语：需求优先级矩阵、验收标准、工作量估算、需求追溯、代码审查、测试覆盖率。
- 上下文候选：Agent 消息上下文、工作流执行上下文、反馈分析上下文；平台运行模式(centralized)。
- 基础设施术语：PostgreSQL、Redis、Nginx、Prometheus、GitHub Actions、Docker。

## 关联文档
- AGENT_CENTRIC_ARCHITECTURE.md(D05)：本文档是 D05 架构中 Agent 体系/协调器/脚手架的具体代码实现。
- AGENT_IMPLEMENTATION_PLAN.md(D07)：本文档的模块划分对应 D07 第 1-2 季度开发任务分解。
- AGENT_USER_INTERACTION_DESIGN.md(D08)：本文档的微信/语音集成部分与 D08 的交互入口设计互补。
