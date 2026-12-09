# Meta-Agent V2 设计对齐文档(草案)

> 依据:人类 2026-12-06 提供的完整思路(十阶段端到端 + 审计 + 插件化产品形态)
> 状态:**已裁决(2026-12-06)**——D7=分期产品化;D1-D4=执行链按推荐落地;先补基建再跑首个闭环。基建已落地(PIPELINE V2 + memory/ + 模板同步)。

## 一、差距分析:愿景 vs 现状

| 愿景要素 | 现状 | 判定 |
|---|---|---|
| 1 Bootstrap 接入 | bootstrap 技能已建并冒烟验证 | 【已建】 |
| 2 Product Interview | product-interview 技能 | 【已建,未在真实项目跑过】 |
| 3 Event Storming | event-storming 技能;主项目已跑通 | 【已建已验证】 |
| 4 战略+战术设计 | tactical-design 技能;主项目 3/9 上下文已批准 | 【已建部分验证】 |
| 5 Context Hygiene | 现为"按需加载的纪律技能" | 【升级:升格为正式阶段 5 校验门——待裁决 D5】 |
| 6 Task Packaging 拆解 | task-packaging 技能;Epic/Story 已跑通 | 【已建已验证】 |
| 7 Developer Execute | executor 预设 + 任务包存在,**从未真实执行过代码** | 【核心缺口 D1】 |
| 8 Code Quality & Build | 不存在(静态检查/构建/模型一致性校验) | 【核心缺口 D2】 |
| 9 Deliver & Verify | 不存在(提交/部署/验收测试) | 【核心缺口 D3】 |
| 10 Feedback & Iteration | 不存在(失败回流规则) | 【核心缺口 D4】 |
| 审计/过程资产 | DECISIONS.md + 各阶段文档 | 【部分:缺 per-run 日志约定——D6】 |
| 插件化+Web 看板+可观测 | 不存在 | 【产品化终态——D7,建议分期】 |

**结论:前半程(1-6)已建成并部分验证;你的思路补的正是后半程(7-10)——从"设计图纸"到"可运行软件"的闭环,以及审计与产品化。**

## 二、对齐决策点

### D1 执行链怎么落地(阶段 7)
- **推荐**:任务包 → executor subagent(fresh context,载荷=四件套+白名单)→ 在工作区写代码+测试 → 跑 verify → report.md 落任务包目录。主会话只见摘要。
- executor 已有预设(你的 agent-studio),但**派单路径未绑定预设**(架构审查弱点 1)——本次一并修:派单 prompt 引用预设 promptSet 或绑定预设。

### D2 质量门(阶段 8)
- 静态检查/构建:executor subagent 用 bash 跑(ruff/pytest/build),结果进 report.md
- **DDD 一致性校验**(对照图纸):reviewer subagent 读任务包 context.yaml + 生成的代码 diff,断言聚合/命令/事件名与图纸一致——这是"编码不脱离图纸"的机制保障
- 失败 → 回流规则见 D4

### D3 交付验证(阶段 9)
- 本地:present 交付 + git 提交(工作区已有 git)
- 测试环境/CI:**MVP 阶段先到"本地构建+测试全绿+present"为止**;Github/部署按项目需要后置(避免过早引入基础设施复杂度)

### D4 回流规则(阶段 10)——建议简单明确
1. executor 单任务内失败 → 自修一轮;二败 → 停,澄清项进 agent_review.md 交人类
2. 设计级问题(图纸本身错)→ 退回战术设计阶段,重审批,**下游任务冻结不盲目继续**
3. 测试失败 → executor 在白名单内修;涉及图纸 → 走 2
4. 一切回流记录进 DECISIONS.md(标记"回流")

### D5 Context Hygiene 升格为阶段 5(便宜,建议直接做)
- 战术设计完成后、任务包切分前,强制一道校验门:统一语言一致性(术语表核对)、跨上下文事件契约交叉核对(如 C3→C4 字段对齐——今天手工做的那类检查制度化)、冲突清单
- 产出 `docs/ddd/hygiene-report.md`,人类确认后才进拆解

### D6 审计层(过程资产)
- 新增 `docs/memory/` 约定:每个阶段 run 一条记录(阶段/run ID/参与 agent/输入引用/输出引用/决策/耗时)
- DECISIONS.md 继续做决策审计线;memory/ 做过程审计线
- Token 消耗:阶段边界由 orchestrator 用 token-meter 记录(粗粒度即可)

### D7 产品化时机——**建议分期,这是最大的分歧点**
- **Phase 1(现在)**:文件约定即可——状态机(state.md)、审计(memory/)、看板数据其实**已经是文件**,一个未来插件可以直接读
- **Phase 2(流水线在真实项目端到端跑通一次后)**:再写真正的 DSH 插件(host:工具+状态服务;client:Web 看板/可观测/Prompt 编辑)
- 理由:插件开发(host+client 双端)是数天量级的大工程;先让流水线跑通一次再建 UI,避免给未验证的流程建界面。**插件化是终态形态,不是前置条件。**

## 三、目标架构(V2)

```
接入:bootstrap 技能(一句话)
  ↓
阶段 1-6:现有技能流水线(已建)
  ↓
阶段 5(新增):hygiene-report 校验门
  ↓
阶段 6:拆解(已建)
  ↓
阶段 7:executor subagent 编码(预设绑定修复)
  ↓
阶段 8:质量门(reviewer subagent 对照图纸校验 + 静态检查/构建)
  ↓
阶段 9:present 交付 + git 提交
  ↓
阶段 10:回流规则(D4)→ 归档 memory/
  ↓
全程:DECISIONS.md(决策线)+ memory/(过程线)+ ask_user_question(审批门)
  ↓
终态:Phase 2 插件化(读上述文件 → Web 看板/可观测/Prompt 编辑)
```

## 四、待人类裁决

- D1/D2/D3/D5/D6:按推荐直接落地?(执行链/质量门/交付止于本地/hygiene 升格/memory 约定)
- D7:产品化分期——先文件约定后插件,还是现在就启动插件开发?
- 首个端到端验证任务:S4-1-1(任务包已就绪,剩 C2/C3 两项小澄清)跑真实执行闭环?
