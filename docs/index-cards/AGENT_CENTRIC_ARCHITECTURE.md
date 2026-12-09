# L1 卡:智能房屋出租管理系统 - Agent-Centric开发运维架构
- L0 ID: D05
- 原文:Doc/AGENT_CENTRIC_ARCHITECTURE.md(1442 行)

## 章节结构
- 🎯 核心理念转变
- 🤖 Agent体系架构设计
- 🔄 Agent工作流设计
- 🧠 Agent核心能力设计
- 🔧 Harness(脚手架)设计
- 🔄 Loop(自主循环)设计
- 🧩 Agent间通信与协作
- 🎯 人类-Agent交互设计
- 📊 知识管理与学习系统
- 🚀 部署与运行架构
- 📈 演进路线图
- ⚠️ 挑战与应对
- 🎯 成功指标

## 关键内容
- 核心理念：开发运维的主体从人类转为 Agent，人类退居意图表达、关键决策、监督三类角色；全流程(需求→运维)闭环自治 + 能力渐进增强。
- 五层架构：人类交互层 → Agent协调层(主控/协调器) → 专业Agent层(需求/产品/架构/开发/测试/部署/运维/客服 8 类) → 工具与资源层 → 执行环境层。
- 主控 Agent 契约：orchestrate() 按意图分解任务(如 develop_rental_management_system 拆成 7 类任务)→ 规划工作流 → 分配资源 → 选 Agent 执行；结果带 needs_human_confirmation 标志时请求人类确认/否决，否决后调整任务重跑。
- 六大工作流：需求获取、产品设计(用户画像：小县城房东 40-60 岁)、架构设计(技术选型基于现有 Flask+SQLite 电费系统)、开发(测试覆盖率 ≥80%)、部署运维(重点监控租金收缴率)、在线使用与进化(客服→需求进化→回到需求阶段闭环)。
- 脚手架三件套：AgentHarness(按类型装配能力/工具/知识/记忆/通信/学习)、DevelopmentHarness(建项目骨架+CI/CD)、DeploymentHarness(环境检查→构建→部署→健康检查→监控)。
- 三个自主 Loop：开发-反馈循环、运维优化循环、用户反馈循环；Agent 间走 MessageBroker+RabbitMQ/Kafka，消息带 id/时间戳/优先级/requires_response，多 Agent 评估用加权平均整合。
- 人类-Agent 接口：意图置信度 <0.7 时主动请求确认；微信入口以 "@管家" 命令前缀分发(开发/查询/修改/帮助)，会话上下文按用户维护。
- 知识体系：知识图谱(Neo4j)存 House/Tenant/Contract 实体与 HAS_TENANT/HAS_CONTRACT 关系及规则(如活跃合同生成账单)；向量库存代码/需求相似性；ExperienceLearning 从经验提取模式反哺决策。
- 部署形态：K8s Pod 编排各 Agent，agent-platform.yaml 按 Agent 注入环境变量(专业化/语言/框架/监控工具)；演进四阶段：基础平台(3-6 月)→ 专业 Agent(6-12 月)→ 自主循环(12-18 月)→ 完全自治(18-24 月)。挑战应对：协调复杂性靠分层协调+责任边界，代码质量靠多轮迭代+人类审查，安全靠扫描+脱敏+权限，伦理上人类最终责任、决策可解释可追溯。

## 领域线索(供事件风暴用)
- 聚合候选：House(空闲/已租/维修状态)、Tenant(credit_score)、Contract(start/end/rent/deposit)、Payment/账单、维修工单。
- 业务术语：租金账单、押金(1-2 月租金)、合同到期提醒、维修响应 ≤24h、租金收缴率、空置率。
- 上下文候选：Agent 编排上下文、意图理解上下文、微信会话上下文、经验学习上下文；用户类型 landlord/tenant/property_manager。
- 监管约束：租赁合同备案、押金监管、个人信息保护(另含用户类型 landlord/tenant/property_manager)。

## 关联文档
- AGENT_IMPLEMENTATION_DETAILS.md(D06)：本文档的 Agent 基类/协调器/工具在此落地为可运行代码框架。
- AGENT_IMPLEMENTATION_PLAN.md(D07)：本文档的演进路线图细化到季度级实施计划与团队/预算。
- AGENT_USER_INTERACTION_DESIGN.md(D08)：本文档"人类交互层+微信接口"面向房东场景的产品化交互设计。
