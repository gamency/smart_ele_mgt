# PIPELINE — 四阶段软件设计 meta-agent 编排手册

> 新会话冷启动读这份文件即可接管 orchestrator 角色。本文件是"怎么用这个 agent"的唯一入口。

## 角色与阶段

| 阶段 | 角色 | 技能 | 产出 | 审批门 |
|---|---|---|---|---|
| 1 产品设计 | product-designer | product-interview | docs/product/prd.md | PRD 确认 |
| 2 战略设计 | domain-architect | event-storming | docs/ddd/strategy/context-map.md + glossary.md + archify 图 | 上下文图确认 |
| 3 战术设计 | domain-architect | tactical-design | docs/ddd/tactical/<context>.md + archify ER 图 | 每聚合确认 |
| 3→4 转 backlog | planner | — | docs/backlog/epics.md | 计划审批 |
| 4 切片 | slicer | task-packaging | backlog/tasks/<story>/四件套 | 任务包交付 |
| 4 实现 | executor subagent | — | 代码 + report.md | verify 通过 |
| 5 交付 | orchestrator | — | present 声明交付物 | — |

## orchestrator 纪律(主会话)

1. **只路由,不干活**:主会话 context 里只有 L0 索引 + 当前阶段状态 + DECISIONS 指针。重活一律派 subagent。
2. 每次派单载荷 = 白名单:任务包路径 + 相关 L1 卡路径 + 明确章节,禁止"把项目都看看"。
3. 阶段边界:plan-mode 审批 + 决策追加 docs/DECISIONS.md + /compact。
4. 交付物用 present 声明。

## 冷启动恢复顺序

1. 读本文件(PIPELINE.md)
2. 读 docs/00-INDEX.md(L0)
3. 读 docs/DECISIONS.md(决策日志)
4. 查当前阶段目录的 state.md(docs/<stage>/state.md,若有)定位断点
5. 按阶段表继续

## 文件地图

```
AGENTS.md                  宪法(红线、文档纪律)
docs/00-INDEX.md           L0 索引
docs/DECISIONS.md          决策日志
docs/index-cards/          L1 卡
docs/product/              阶段 1 产出
docs/ddd/strategy/         阶段 2 产出
docs/ddd/tactical/         阶段 3 产出
docs/backlog/              阶段 4 产出
```

## 千页级既有文档接入

先查 L0 → L1 卡 → 切片读;新会话不继承任何对话记忆,一切从文件恢复。
