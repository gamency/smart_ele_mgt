# C4 Story 拆解(Step 2/3)

- **状态**:已确认(2026-12-06;9 个 Story 通过,首个任务包从 S4-1-1 开始)(待人类确认 Story 清单)
- **阶段**:阶段3→4 衔接 · planner 角色 · Map-Reduce 纪律 Step 2
- **本轮边界**:只拆 C4;拆完停下等人类确认,不越界拆 C5/其他上下文
- **依据载荷(白名单)**:docs/ddd/tactical/c4-billing-payment.md(已批准)、docs/backlog/epics.md(已确认)
- **Story ID 规范**:S4-<Feature序号>-<序号>

## 0. 拆解纪律(本轮预设)

| 法则 | 落实 |
|---|---|
| Story = 用户场景/验收标准 | 每条均为「作为<房东>,我希望<能力>,以便<收益>」;禁 CRUD 式拆分 |
| 仅当 Feature 过复杂才拆 | F-C4-1/F-C4-2/F-C4-3 各拆 2(行为族分离,对应 slicer 五尺子"一包一聚合一行为族");F-C4-4 单 Story |
| 可独立切任务包 | 每个 Story 的验收标准均可映射聚合命令 + 不变量断言,granularity 允许 slicer 纵向闭环切包 |
| 追溯锚点 | 来源锚点指向 c4-billing-payment.md 的聚合/命令/服务/ACL 小节 |
| 悬置项 | G4(一账多收)/G6(退款)/G8(周期错位)/G10(合租拆账)后置,不阻塞本轮 Story |

## 1. Story 清单(4 Feature → 9 Story)

| Story ID | 所属 Feature | 用户故事(作为...我希望...以便...) | 验收标准 | 来源锚点 | 依赖 |
|---|---|---|---|---|---|
| S4-1-1 | F-C4-1 账单生成与分项并入闭环 | 作为房东,我希望系统按租约条款每月自动生成应收账单(月中起租按天折算),以便无需手工逐张开账且金额准确 | ① 每月1日调度对 active 租约生成 (租约,自然月) 账单,重复生成 no-op(INV-B7);② 起租非1日:首月房租=月租×起租天数÷当月天数 ROUND_HALF_UP(INV-B4;例:15日起租、月租3000 → 3000×16/31);③ 应缴日取 C3 条款付款日,年递增按条款生效;④ 租约终止当月折算至终止日,之后周期停账;⑤ 生成事件「账单已生成」,初始仅含房租行 | c4-billing-payment.md#RentBill(generateBill/INV-B4/B7)、#BillGenerationService、ACL 表1 | C3「租约已创建」「合同已签订」事件(上游待设计);无内部 Story 依赖(根) |
| S4-1-2 | F-C4-1 | 作为房东,我希望水电用量与公共分摊经事件自动并入未核销账单,以便账单金额完整、对账有据 | ① 水电金额=用量×单价(C5)、公共分摊额直接入账(C9),经 ACL 翻译并入;② INV-B1:应收总额=各分项之和(Decimal 两位);③ INV-B7:sourceEventId 幂等,重复消费同一事件只加一行,账单内只增不改;④ INV-B3:paid/waived 账单拒绝并入;⑤ 待抄表期间水电行留空、房租先行(G2 已裁决);⑥ 月末未付清账单投影「账单缺口已识别」(只读,C4 发件/C8 收件) | c4-billing-payment.md#RentBill(addBillLines/BillLine/INV-B1/B3/B7)、ACL 表2/表3 | S4-1-1(账单须先生成);C5「用量已计算」、C9「分摊已计算」事件 |
| S4-2-1 | F-C4-2 收款确认闭环 | 作为房东,我希望登记实收并在确认后同事务应用到账单,以便实收与账单状态一致、永不超额 | ① submitPayment:金额>0 且 Decimal 两位,方式∈{现金,转账,微信},状态→pending(INV-P1);② confirmPayment 与 RentBill.applyPayment 同事务(R6),任一守卫失败整体回滚;③ INV-B2:累计实收≤应收,超额整体失败、不产生部分超额;④ INV-P2:仅 confirmed 记录可被账单应用;INV-P4:一笔实收只归属一条账单;⑤ 付清发「账单已结清」,确认发「收款已确认」,待确认队列可查询 | c4-billing-payment.md#PaymentRecord(submitPayment/confirmPayment/INV-P1/P2/P4)、#RentBill(applyPayment/INV-B2)、#PaymentConfirmationService | S4-1-1(账单须存在) |
| S4-2-2 | F-C4-2 | 作为房东,我希望作废误收的收款并同步回滚账单累计,以便纠错留痕且账实相符 | ① voidPayment:confirmed 记录作废必带原因与操作人(INV-P5);② 作废时账单侧实收累计同事务回滚(R6);③ confirmed 后金额/方式/账单归属不可改,纠错只能走 voidPayment(INV-P3);④ 发出「收款已作废」事件 | c4-billing-payment.md#PaymentRecord(voidPayment/INV-P3/P5) | S4-2-1(须先有 confirmed 记录) |
| S4-3-1 | F-C4-3 逾期与滞纳金闭环 | 作为房东,我希望应缴日过后未付清账单自动标记逾期(超7天标红),以便催收有据 | ① 每日调度 markOverdue:now>应缴日且状态∈{pending,partial} → 记逾期事实 overdueSince 并发「租金已逾期」(INV-B5);② paid/waived 永不逾期,markOverdue 对已付清 no-op;③ 逾期≥7天置标红展示标记,逾期事实与展示标记分离(G7 已裁决);④ OverdueScanner 按 findOverdueAsOf(cutoff) 扫描 | c4-billing-payment.md#RentBill(markOverdue/INV-B5)、#OverdueScanner、G7 | S4-1-1、S4-2-1(账单与实收链路就绪) |
| S4-3-2 | F-C4-3 | 作为房东,我希望逾期账单按周期计收滞纳金并入账单,以便逾期有成本且费率可调 | ① 逾期后按账单周期 applyLateFee:滞纳金作为新分项入账,发「滞纳金已产生」;② INV-B6:只对未付清余额计、每周期最多一次,重复 applyLateFee 幂等 no-op;③ G1 已裁决:按月计·全额基数(房租+水电),不足最低额按最低额,费率/最低额取自 settings 不硬编码;④ LateFeePolicy 纯函数:未付清100 → 10(最低额)、1000 → 50(5%) | c4-billing-payment.md#RentBill(applyLateFee/INV-B6)、#LateFeePolicy、G1 | S4-3-1(须先逾期)、S4-1-2(复用分项并入机制) |
| S4-4-1 | F-C4-4 账单减免闭环 | 作为房东,我希望对未付清账单做减免并留痕,以便灵活处理特殊情况且操作可追溯 | ① waiveBill:仅 pending/partial 可减免,paid 后拒绝(INV-B3);② 原因必填,单操作人留痕(G5;审批流后置);③ 减免后拒绝一切收款确认与分项并入(INV-B3);④ 发「账单已减免」事件 | c4-billing-payment.md#RentBill(waiveBill/INV-B3)、G5 | S4-1-1、S4-2-1 |

## 2. 依赖链与并行波次

```
S4-1-1(根:账单生成)
 ├── S4-1-2(分项并入)──┐
 └── S4-2-1(收款确认)──┼── S4-3-1(逾期标记)── S4-3-2(滞纳金)
                       ├── S4-2-2(收款作废)
                       └── S4-4-1(账单减免)
```

| 波次 | Story | 并行关系 |
|---|---|---|
| Wave 1 | S4-1-1 | 唯一根,阻塞全部下游 |
| Wave 2 | S4-1-2 ∥ S4-2-1 | 两链并行,互不依赖 |
| Wave 3 | S4-2-2 ∥ S4-3-1 ∥ S4-4-1 | 三者仅分别依赖 Wave 2,彼此独立,可并行 |
| Wave 4 | S4-3-2 | 依赖 S4-3-1 + S4-1-2,收尾 |

- 外部事件依赖:C3(租约/合同)、C5(用量)、C9(分摊)为上游待设计上下文;Story 内以事件契约桩先行,不阻塞 C4 内部并行。
- 关键路径:S4-1-1 → S4-2-1 → S4-3-1 → S4-3-2(计费主链)。

## 3. 待人类确认(本轮停点)

1. **Story 清单**:9 条 Story 的粒度与验收标准是否合适(过粗请按行为族继续拆,过细请合并)?
2. **F-C4-2 拆法**:收款确认与收款作废拆为两条是否认可(同属一个 Feature,行为族分离便于 slicer 切包)?
3. **建议首个确认 Story:S4-1-1 账单自动生成**——计费闭环主链起点,验收标准最全(含折算/幂等/停账),且其 ACL 表1 消费模式是 C5 事件契约的对齐基准;确认后即可派 slicer 切首个任务包。
4. **悬置项**:G4/G6/G8/G10 按 epics.md 裁决后置,不在本轮 Story 中展开。

> 草稿待确认;确认后由 orchestrator 追加 docs/DECISIONS.md,再进入 Step 3 任务包切分。
