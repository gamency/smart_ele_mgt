# DECISIONS — 决策日志

> append-only。每行:日期 | 决策 | 依据 | 影响的文档。新会话冷启动时先读本文件恢复上下文。

- 2026-12-06 | meta-agent 初始化:5 个方法论技能安装到用户级技能根(/mnt/ai-storage/dsh/skills/),任何项目可用 | 技能机制热发现已验证 | 全局
- 2026-12-06 | 文档金字塔落地:Doc/ 24 篇全部登记 L0(docs/00-INDEX.md)+ 生成 24 张 L1 卡(docs/index-cards/) | 6 个 subagent 并行生成,行数合规,抽查质量达标 | docs/00-INDEX.md, docs/index-cards/*
- 2026-12-06 | **[待决策]** 出租 schema 冲突:D16 Design_V2 用房间中心(tenancy_records/rent_bills),D14 DATABASE_DESIGN 用房屋中心(houses/contracts/transactions) | agent-4 发现,两张卡已互标 | D14, D16 — 阶段 2 事件风暴时向人类裁决
- 2026-12-06 | **A1 已裁决**:出租 schema 采用 D16 房间中心为基座(复用 rooms 扩列、rent_bills 统一房租+水电+公共分摊、应收实收分离),D14 的 reminders/维修状态机/信用评分等作为增量移植清单 | 人类裁决,agent 草稿倾向一致;理由:与现有生产系统同构避免双源真相 | D14, D16, context-map.md
- 2026-12-06 | **A3 已裁决**:公共支出独立成上下文 C9(电梯维保/公共水电归集与分摊规则,向 C4 提供分摊金额) | 人类裁决,与草稿倾向一致 | context-map.md
- 2026-12-06 | **C4 战术设计已批准**:RentBill(应收:分项守恒/实收上限/核销锁定/幂等)+ PaymentRecord(实收确认:确认前置/不可变/作废回滚);6 值对象、4 领域服务、2 仓储契约、3 ACL 翻译表 | 五把尺子自检全过,人类审批通过 | c4-billing-payment.md
- 2026-12-06 | **G1 已裁决**:滞纳金按月计、对未付清全额计,最低 10 元,费率入 settings | 人类裁决 | c4-billing-payment.md
- 2026-12-06 | **G2 已裁决**:水电生成后补并入(房租先行,用量确认后 addBillLines) | 人类裁决 | c4-billing-payment.md
- 2026-12-06 | **G3 已裁决**:在线支付不进 MVP,仅线下确认通道;微信支付网关后置 | 人类裁决 | c4-billing-payment.md
- 2026-12-06 | **G7 已裁决**:逾期事实=应缴日+1,标红=逾期≥7 天;1/3/7 天提醒梯度归 C7 | 人类裁决 | c4-billing-payment.md
- 2026-12-06 | **C5 战术设计已批准**:Meter(表计档案)/MeterReading(读数)/Usage(用量)/PowerCompanyDaily(供电局核销)四聚合;与 C4 事件契约「用量已计算」字段级对齐 | 五把尺子自检全过,人类审批通过 | c5-metering-billing.md
- 2026-12-06 | **G1 已裁决**:PowerCompanyDaily 供电局核销独立成聚合(一 recordDate 一条、只告警不动钱) | 人类裁决 | c5-metering-billing.md
- 2026-12-06 | **A6 已裁决(术语)**:「供电局核销」归 C5(外部度数核对,只告警不动钱,glossary 注"非资金核销");「对账」专属 C8(应收vs实收缺口) | 人类裁决 | glossary.md, c5-metering-billing.md
- 2026-12-06 | **backlog Step 1 已确认**:9 个 Epic(限界上下文)+ C4/C5 直推 8 个业务闭环 Feature 通过;Step 2 从 C4 开始拆 Story | 人类确认 | epics.md
- 2026-12-06 | **C4 Story 拆解已确认**:4 Feature → 9 Story,依赖波次 S4-1-1 根 → 并行波 → S4-3-2 收尾;首个任务包从 S4-1-1 账单自动生成开始 | 人类确认 | c4-stories.md
- 2026-12-06 | ⚠️ **重要局限声明**:本日全部设计产出(context-map、C4/C5 战术设计、epics、stories、任务包)均基于 Doc/ 内**旧版**文档生成的 L1 卡;人类确认存在更新的权威设计文档(上千页)尚未摄入 | 人类告知 | 全部设计文档 — 待新文档摄入后复核/重推
- 2026-12-06 | **C3 战术设计已批准**:Tenancy(租约)+Deposit(押金)两聚合;「租约条款就绪」事件契约(11 字段)补齐 S4-1-1 澄清项 C1 | 五把尺子自检全过,人类审批通过 | c3-lease-contract.md
- 2026-12-06 | **V2 对齐裁决**:D7=产品化分期(先文件约定后插件);D1-D4=执行链按推荐落地(executor 编码+reviewer 对照图纸校验+本地构建交付+回流规则);首个端到端闭环前先补基建 | 人类裁决 | META-AGENT-V2-DESIGN.md, PIPELINE.md
- 2026-12-06 | **V2 基建落地**:PIPELINE.md 升级(阶段 5 hygiene 门/7-10 执行闭环/审计双线);bootstrap 技能模板同步;memory/ 过程审计线建立 | orchestrator 执行 | PIPELINE.md, memory/
- 2026-12-06 | **A5 已裁决**:「租客信用已更新」由 C2 发布(信用分与及时性是 C2 owns),C4「收款已确认」扩展 paidDate 供料;禁止 C4 直写 C2 领域 | 人类裁决,与 agent 建议一致 | c3-lease-contract.md, c4-billing-payment.md
