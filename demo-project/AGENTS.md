# AGENTS.md — 家庭记账 Web 应用 项目宪法

> 本文件由 meta-agent 模板生成。每个新会话自动加载;它是新会话的唯一入口宪法。
> 方法论技能(product-interview / event-storming / tactical-design / task-packaging / context-hygiene)位于用户级技能根,按阶段加载,不占常驻 context。

## 项目一句话

家庭记账 Web 应用(演示项目,用于验证 meta-agent 跨项目复用):个人/家庭日常收支记录与预算管理。当前处于阶段 1 之前:尚无 PRD。

## 文档纪律(L0/L1/L2 金字塔)

- **任何对话不得整读大文档**。先查 `docs/00-INDEX.md`(L0)→ 相关文档的 L1 卡(`docs/index-cards/`)→ 只按 offset/limit 读 L2 切片。
- 新设计产出写入 `docs/`(prd / ddd / backlog),命名规范:`docs/<阶段>/<主题>.md`,一篇一文件,单篇 ≤ 300 行为佳。
- 每个确认的设计决策立刻追加到 `docs/DECISIONS.md`(append-only),对话不复述决策,只留文件指针。

## 目录约定

```
docs/
  00-INDEX.md        # L0:全量设计文档索引(每篇一行)
  DECISIONS.md       # 决策日志(跨会话记忆)
  index-cards/       # L1:每篇文档一张摘要卡
  product/          # 阶段1产出:PRD
  ddd/strategy/     # 阶段2产出:上下文映射、统一语言
  ddd/tactical/     # 阶段3产出:各上下文战术设计
  backlog/          # 阶段4产出:Epic/Feature/Story + tasks/<story-id>/ 任务包
```

## 红线(违反即返工)

- R1: 跨上下文禁止直写数据库,必须走事件或防腐层 API。
- R2: Domain 层禁止 import ORM 框架,业务规则只在聚合根内。
- R3: 禁止用 mock 掩盖未实现的业务规则。
- R4: 金额一律 Decimal,禁止 float。
- R5: 业务写操作必须幂等(Idempotency-Key)。
- R6: 状态变更与 Outbox 事件必须同事务。

## 阶段流转

阶段边界 = plan-mode 审批门 + 决策落盘。orchestrator(主会话)只路由不干活;重活派 subagent,载荷按白名单。交付用 present。
