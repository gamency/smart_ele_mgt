# PIPELINE — 四阶段软件设计 meta-agent 编排手册(V2)

> 新会话冷启动读这份文件即可接管 orchestrator 角色。本文件是"怎么用这个 agent"的唯一入口。
> V2 变更:阶段 5(Context Hygiene 校验门)、阶段 7-10(执行闭环)补全;审计双线(DECISIONS + memory/)。

## 角色与阶段

| 阶段 | 角色 | 技能/机制 | 产出 | 审批门 |
|---|---|---|---|---|
| 1 接入 | bootstrap | meta-agent-bootstrap 技能 | 宪法+金字塔+手册 | — |
| 2 产品设计 | product-designer | product-interview | docs/product/prd.md | PRD 确认 |
| 3 事件风暴 | domain-architect | event-storming | context-map.md + glossary.md + archify 图 | 上下文图确认 |
| 4 战术设计 | domain-architect | tactical-design | ddd/tactical/<context>.md + ERD 图 | 每聚合确认 |
| 5 上下文校验 | domain-architect | hygiene 清单(见下) | ddd/hygiene-report.md | 校验报告确认 |
| 6 拆解 | planner | task-packaging | backlog epics/stories(Map-Reduce 分步) | 清单确认 |
| 7 编码执行 | executor subagent | 预设绑定 + 任务包四件套 | 代码 + 测试 + report.md | 澄清项裁决 |
| 8 质量构建 | reviewer subagent + executor | 对照图纸校验 + 静态检查/构建 | 校验报告 + 构建结果 | 校验失败→回流 |
| 9 交付验证 | orchestrator | present + git 提交 | 交付物声明 + commit | 验收 |
| 10 反馈回流 | orchestrator | 回流规则(见下) | DECISIONS 回流记录 + memory/ 归档 | — |

## 阶段 5:上下文校验门(hygiene)

战术设计完成后、任务包切分前,强制一道校验,产出 `docs/ddd/hygiene-report.md`:
1. **统一语言一致性**:glossary 术语与设计文档用词核对(对账/核销类歧义重点)
2. **跨上下文事件契约交叉核对**:每个事件的发布方字段 vs 消费方翻译表逐字段对齐(如 C3「租约条款就绪」vs C4 ACL 表 1)
3. **冲突清单**:schema/状态机/枚举跨文档不一致项,逐条给出裁决建议
人类确认后才进入阶段 6。

## 阶段 7:编码执行(executor)

- 派单载荷 = 任务包四件套路径 + 白名单,**fresh context,不加载全量文档**
- executor 以任务包 context.yaml 为唯一设计依据;发现契约缺口 → 停止编码,澄清项写 agent_review.md 交人类
- 单元测试与实现同任务包交付(TDD:先断言后实现)

## 阶段 8:质量构建(两道)

1. **DDD 一致性校验**(reviewer subagent):读任务包 context.yaml + 代码 diff,断言聚合/命令/事件/值对象名与图纸一致;不一致 → 回流阶段 4/7
2. **静态检查与构建**(executor, bash):ruff/格式/构建命令按项目;结果进 report.md

## 阶段 9:交付验证

- present 声明交付物 + git 提交(本地)
- 测试环境/CI 按项目需要后置(MVP 止于本地构建全绿)

## 阶段 10:反馈回流(规则)

1. executor 单任务内失败 → 自修一轮;二败 → 停,澄清交人类
2. 设计级问题(图纸错)→ 退回阶段 4 重设计,重审批,**下游任务冻结**
3. 测试失败 → 白名单内修;涉图纸 → 走 2
4. 一切回流记录进 DECISIONS.md(标"回流")+ memory/

## 审计双线

- **决策线**:docs/DECISIONS.md(append-only,人类裁决全记录)
- **过程线**:docs/memory/(每阶段 run 一条:阶段/run ID/参与 agent/输入引用/输出引用/耗时;阶段边界由 orchestrator 用 token-meter 记 token 消耗)

## orchestrator 纪律(主会话)

1. **只路由,不干活**:主会话 context 只有 L0 索引 + 当前阶段 + DECISIONS 指针
2. 派单载荷 = 白名单路径,禁"把项目都看看"
3. 阶段边界 = 审批门 + 决策落盘 + memory/ 记录 + /compact
4. 交付用 present

## 冷启动恢复顺序

1. PIPELINE.md → 2. 00-INDEX.md → 3. DECISIONS.md → 4. 当前阶段 state.md → 5. memory/ 最近 run

## 文件地图

```
AGENTS.md                  宪法(红线、文档纪律)
docs/00-INDEX.md           L0 索引
docs/DECISIONS.md         决策线(审计)
docs/memory/              过程线(审计)
docs/index-cards/         L1 卡
docs/product/             阶段 2 产出
docs/ddd/strategy/         阶段 3 产出
docs/ddd/tactical/        阶段 4 产出
docs/ddd/hygiene-report.md 阶段 5 产出
docs/backlog/             阶段 6 产出 + tasks/ 任务包
```
