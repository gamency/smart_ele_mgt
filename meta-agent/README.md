# meta-agent — 四阶段软件设计流水线(可移植模板包)

任何新项目三步接入,即可获得完整的设计流水线 agent:

## 接入步骤

1. **复制骨架**:把本目录的 4 个文件复制到新项目根:
   - `AGENTS.md.template` → `<项目>/AGENTS.md`,填好项目一句话和红线
   - `docs/PIPELINE.md` → `<项目>/docs/PIPELINE.md`(直接照用)
   - `docs/00-INDEX.md.template` → `<项目>/docs/00-INDEX.md`,登记既有文档
   - `docs/DECISIONS.md.template` → `<项目>/docs/DECISIONS.md`
2. **建空目录**:`docs/{product,ddd/strategy,ddd/tactical,backlog,index-cards}`(mkdir 即可)
3. **开新会话**:方法论技能(product-interview / event-storming / tactical-design / task-packaging / context-hygiene)在用户级技能根,任何项目自动可见,无需安装。新会话里说"按 PIPELINE 跑阶段 1"即开始。

## 组成

| 层 | 内容 | 位置 |
|---|---|---|
| 方法论层 | 5 个技能:访谈/事件风暴/战术设计/任务包/上下文纪律 | 用户级技能根(全局,已装) |
| 宪法层 | AGENTS.md:红线 + 文档纪律 | 每项目一份 |
| 记忆层 | L0 索引 / L1 卡 / L2 切片 + DECISIONS 决策日志 | 每项目 docs/ |
| 编排层 | PIPELINE.md:角色表 + 冷启动恢复顺序 | 每项目 docs/ |

## 机制说明(为什么不撑爆 context)

- 技能按需加载,不调用不占 context
- 千页文档走 L0→L1→切片,任何对话不整读
- 每阶段重活派 subagent,父会话只见摘要
- 决策全部落盘,新会话冷启动从文件恢复
