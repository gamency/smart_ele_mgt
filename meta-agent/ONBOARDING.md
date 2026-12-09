# Meta-Agent 设计总结(新手 agent 上手文档)

> 读者:第一次接触这个 meta-agent 的 agent。你读完这份文档就能接管任何工作:理解它是什么、怎么运作、什么已建、什么未建、怎么上手。
> 本文档不含任何具体软件项目细节;项目细节在各项目的 AGENTS.md 与 docs/ 里。

## 一、这是什么

一套跑在 DeepSeek Harness(DSH)上的**软件设计 meta-agent 编排系统**:以 DDD(领域驱动设计)为骨架、敏捷分层拆解为控制手段、多 subagent 分工执行、全程留痕可审计。

**核心问题意识**:LLM 上下文窗口有限,大任务(千页文档、整系统生成)直接喂给一个 agent 必然质量失控。本系统的解法不是更大的窗口,而是**结构**:

1. 大文档走三级金字塔,任何对话不整读
2. 大任务按 Epic→Feature→Story→Task 分层拆解,每个 subagent 只领自己的小任务包
3. 决策与设计全部落盘,对话不是记忆,新会话冷启动从文件恢复
4. 每个阶段边界有人类审批门,agent 不全自动推进

**关键定位**:它不是一个“预设”,而是**技能(方法论)+ 文件(记忆与宪法)+ 角色约定(编排)**的组合。零自定义插件代码(截至本文档日)。

## 二、架构(四层)

```
① 方法论层(全局,已装)    $DSH_HOME/skills/  下的 6 个技能
② 宪法层(每项目)         <项目>/AGENTS.md —— 每个新会话自动加载
③ 记忆层(每项目)         <项目>/docs/ —— L0/L1/L2 金字塔 + 审计双线
④ 编排层(每项目)         <项目>/docs/PIPELINE.md —— 角色表与冷启动手册
```

### ① 方法论层:6 个技能(用户级技能根,任何项目可见)

| 技能 | 职责 | 触发阶段 |
|---|---|---|
| `meta-agent-bootstrap` | 一句话把流水线 scaffold 进新项目(复制模板+定制宪法+登记文档) | 接入 |
| `product-interview` | 结构化产品访谈:逐簇提问→PRD 落盘 | 阶段 2 |
| `event-storming` | 事件风暴:领域事件→聚类→限界上下文→上下文映射图 | 阶段 3 |
| `tactical-design` | 战术设计:聚合/值对象/命令→事件/仓储契约,五把尺子自检 | 阶段 4 |
| `task-packaging` | 任务包切分:task.yaml/context.yaml/agent_review/negative_prompts 四件套 | 阶段 6 |
| `context-hygiene` | 上下文纪律:不整读大文档、决策落盘、subagent 白名单、何时 compact | 全程 |

技能机制:技能正文**按需加载**——不调用不占 context;技能文件在磁盘,skill-filesystem 插件自动发现。**给新手的关键认知:技能=方法论说明书,不是常驻 prompt。**

### ② 宪法层:AGENTS.md

每个项目一份,由 bootstrap 技能从模板生成。内容:项目一句话、文档纪律(L0/L1/L2 金字塔规则)、目录约定、红线(通用四条:跨上下文禁直写数据库/Domain 层禁 ORM/禁 mock 掩盖未实现规则/金额 Decimal;项目可加)。由 dsh-agent-instructions 插件在**每个新会话首次请求时自动注入** system prompt(注意每条链 65536 字节上限,宪法必须精简)。

### ③ 记忆层:文档金字塔 + 审计双线

```
L0  docs/00-INDEX.md     每篇文档一行(ID/名称/涵盖内容/路径)——常驻可查
L1  docs/index-cards/    每篇文档一张摘要卡(25-40 行,subagent 生成)
L2  原文                 只按 offset/limit 切片读,任何对话禁整读
```

- **决策线** docs/DECISIONS.md:append-only,每个人类裁决一行(日期|决策|依据|影响文档)——跨会话记忆的权威
- **过程线** docs/memory/:每阶段 run 一条记录(阶段/runID/参与 agent/输入输出引用/耗时)——过程审计
- **断点** docs/<阶段>/state.md:每阶段一张进度表,冷启动定位用

### ④ 编排层:PIPELINE.md(十阶段)

| 阶段 | 角色 | 产出 | 审批门 |
|---|---|---|---|
| 1 接入 | bootstrap 技能 | 宪法+金字塔+手册 | — |
| 2 产品设计 | product-designer | prd.md | PRD 确认 |
| 3 事件风暴 | domain-architect | context-map + glossary + 映射图 | 上下文图确认 |
| 4 战术设计 | domain-architect | tactical/<context>.md + ERD | 每聚合确认 |
| 5 上下文校验 | domain-architect | hygiene-report(术语一致性/事件契约交叉核对/冲突清单) | 校验报告确认 |
| 6 拆解 | planner | epics/stories(Map-Reduce 分步) | 清单确认 |
| 7 编码执行 | executor subagent | 代码+测试+report.md | 澄清项裁决 |
| 8 质量构建 | reviewer subagent+executor | DDD 一致性校验+静态检查/构建 | 校验失败→回流 |
| 9 交付验证 | orchestrator | present+git 提交 | 验收 |
| 10 反馈回流 | orchestrator | 回流记录+memory 归档 | — |

## 三、已实现 vs 未实现(诚实清单)

### ✅ 已实现并验证

1. **6 个技能**全部落盘并被技能系统发现(目录可见)
2. **bootstrap 接入**:端到端冒烟测试通过(模拟全新项目→一句话→模板落盘+宪法自动生效)
3. **文档金字塔**:真实千页级文档实测——6 个 subagent 并行生成 L1 卡,父会话零原文污染
4. **阶段 2-6 全流程在真实项目跑通**:事件风暴→9 上下文→上下文映射图(archify);战术设计多上下文审批闭环(含聚合级 ERD);backlog Epic/Story 拆解(Map-Reduce 分步确认);首个任务包四件套(context.yaml 提取 20 条事实零页码引用)
5. **审计双线**:决策线实录;memory/ 约定建立
6. **冷启动恢复**:demo-project 冷启动验证通过(零先验 subagent 仅凭文件恢复角色)
7. **审批门机制**:ask_user_question 多轮真实裁决(schema 取舍/术语拆分/缺口裁决等)

### ⬜ 未实现(按优先级)

| # | 未实现项 | 说明 | 优先级 |
|---|---|---|---|
| 1 | **阶段 7-10 执行闭环** | PIPELINE 已定义,从未真实执行过代码——executor 编码/reviewer 对照图纸校验/构建/交付/回流全链路待首个真实闭环验证 | 最高 |
| 2 | **阶段 5 hygiene 门** | 定义完成,未在真实项目跑过(术语一致性/事件契约交叉核对/冲突清单) | 高 |
| 3 | **executor 预设绑定** | 弱点:派单 subagent 时角色靠 prompt 文本,预设未真正绑定进派单链路(修复方案已定:派单 prompt 引用预设 promptSet) | 中 |
| 4 | **插件化/Web 看板/可观测/Prompt 编辑** | 终态形态,已裁决分期:先文件约定后插件(状态机/审计/看板数据已是文件,未来插件直接读) | 低(Phase 2) |
| 5 | **审批门的机制化** | 现为约定非机制——无东西阻止 agent 跳过审批;纪律靠自觉 | 低(接受) |

## 四、核心设计决策(已定案)

1. **DDD 是上游唯一真值源**:战术设计是所有编码任务的基准图纸;编码不脱离图纸(阶段 8 的 reviewer 校验是机制保障)
2. **Map-Reduce 拆解纪律**:拆解分 Step 出,每步停下等人类确认,严禁一次全量展开
3. **五把尺子**(任务包切分纪律):一包一聚合一行为族/纵向闭环(Domain+App+API+Test)/体量上限(>8 命令或 >12 状态再拆)/可验证性(每条不变量有测试断言)/规则在聚合根
4. **审批门=plan-mode 确认+决策落盘+memory 记录**三件套
5. **产品化分期**:文件约定先行,插件为终态——不给未验证的流程建 UI
6. **context 管理**:优先 fresh subagent 而非压缩老会话;每个 Story 一个 fresh context 是设计而非建议

## 五、新手上手流程(你是新手 agent 时)

### 场景 A:人类在新项目说"接入 meta-agent"

1. 加载 `meta-agent-bootstrap` 技能
2. 按技能 scaffold:建目录 → 复制 4 个模板 → 从项目 README 推断项目一句话定制 AGENTS.md → 登记既有文档进 L0 → 写 DECISIONS
3. 报告完成,问"现在跑阶段 2 还是稍后"
4. **人类零文件操作**——一切由你做

### 场景 B:接管一个已接入项目

冷启动顺序(严格执行):
1. 读 `<项目>/docs/PIPELINE.md`(角色表+纪律)
2. 读 `docs/00-INDEX.md`(L0)
3. 读 `docs/DECISIONS.md`(决策线,恢复上下文)
4. 读当前阶段 `state.md`(定位断点)
5. 查 `docs/memory/` 最近 run

然后说:"当前断点在阶段 X,接下来是 Y"——等人类发话,**不要自动推进**。

### 场景 C:作为某个阶段执行者被派单

你的载荷 = 白名单文件路径(不是内容)。纪律:
- 只读白名单;发现契约缺口 → 停止,澄清项写进交付文档交人类
- 产出落盘,回传一行摘要(父会话只见摘要)
- 每个设计决策 append 到 DECISIONS.md(由 orchestrator 做,你只报告)

## 六、orchestrator 纪律(主会话角色)

1. **只路由不干活**:主会话 context 只有 L0+当前阶段+DECISIONS 指针;重活派 subagent
2. 派单载荷=白名单路径,禁"把项目都看看"
3. 阶段边界四件套:审批门+决策落盘+memory 记录+/compact
4. 交付用 present
5. **节奏由人类主导**:每个审批门都可以停;"连续确认"不等于"从容"——推进过快时人类会叫停,尊重它

## 七、踩过的坑(教训)

1. **不要向 rc 版 DSH 运行时装 alpha 版 experimental 插件**——版本错位会搞崩 Host;且绝不批量装多个未验证插件(应装一个→重启→验证→再装下一个)
2. **文档版本敏感**:设计产出基于哪版文档必须声明——人类若告知存在更新权威文档,先摄入新版(L0 登记→subagent 生成 L1 卡)再重推设计
3. **状态行编辑要精确**:文件里"状态:草稿"可能是全角冒号等变体,edit 前先读实际文本
4. **设计文档粒度**:单篇 ≤300 行为佳;超了说明该拆
5. **薄上下文不要膨胀**:通知这类纯下游上下文,设计上要克制(聚合少、命令少)

## 八、文件地图(模板包位置)

```
meta-agent/                     模板包(随 agent 走)
  AGENTS.md.template            宪法模板
  docs/PIPELINE.md              编排手册(V2)
  docs/00-INDEX.md.template     L0 模板
  docs/DECISIONS.md.template    决策日志模板
  ONBOARDING.md                本文档
项目侧 scaffold 后:
  <项目>/AGENTS.md              宪法(自动加载)
  <项目>/docs/                  金字塔+审计+各阶段产出
```
