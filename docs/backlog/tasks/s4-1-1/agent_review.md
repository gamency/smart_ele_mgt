# agent_review.md — S4-1-1 设计审查:逻辑冲突与缺口

审查依据:docs/ddd/tactical/c4-billing-payment.md(已批准)+ docs/backlog/c4-stories.md(已确认)。
**若下表非空,executor 必须停止编码,先由 orchestrator 将澄清项转交人类裁决。**

## 必须澄清项(阻塞编码)

### C1. ACL 表1 上游事件字段清单不足以支撑 generateBill(阻塞)
- **设计现状**:ACL 表1 只声明「租约已创建」「合同已签订」携带 {起租日, 月租金, 递增率, 付款日};「租约已终止」「合同已到期」只写"停止后续生成 + 当月折算至终止日"。
- **缺口**:
  1. **租约标识字段未定义**——generateBill(tenancyId, period) 的 tenancyId 从哪个字段来?事件契约未列出租约 ID。
  2. **终止日(end_date)字段未定义**——"终止当月折算至终止日""end_date 之后的周期不再生成"依赖终止日期,但事件字段清单里没有它。
  3. **"active 租约"的当前状态获取契约未定义**——BillGenerationService"经 ACL 拉取 C3 active 租约",是事件溯源投影(谁维护投影存储?)还是 ACL 查询 API(接口签名?)?设计只给了消费模式,没给拉取契约。
- **影响**:没有这三项,调度层和翻译层无法实现,executor 只能猜字段名。
- **建议**:在 ACL 表1 补一行"拉取契约":`getActiveTenancies() → [{tenancyId, startDate, monthlyRent, increaseRate, paymentDay, endDate}]`,并明确事件字段含 tenancyId / end_date。

### C2. 年递增的生效规则未定义(阻塞)
- **设计现状**:ACL 表1 只写"年递增按条款生效",递增率字段存在,但**从哪天起算一年、递增后月租快照存在哪**均未定义。
- **影响**:每月1日调度对 second year+ 的租约生成全额月租时,金额取哪一档无法确定;本包若实现调度循环就会撞上。
- **建议**:裁决"递增自起租日周年起生效,新档月租随条款事件下发并快照到账单生成参数"或明确"递增后置,首版恒取当前月租"。

### C3. 仓储基础设施实现不在白名单 → 纵向闭环断在持久化(阻塞)
- **现状**:白名单只有 Domain + App + API + Test;RentBillRepository 是 interface only,而本项目平铺 Flask、legacy ORM 落在 models.py(白名单外)。
- **影响**:API 层生成端点无法真正落库,executor 要么越界改 models.py,要么用内存假仓储——后者使 API 层无法端到端验证。
- **建议(二选一,由人类裁决)**:
  1. 把仓储基础设施实现纳入本包白名单(新建 `infra/billing/rent_bill_repository.py`,映射到 legacy RentBill 表,不动 models.py 本体);或
  2. 明确本包以"接口 + 测试内存替身"交付,持久化由后续 infra 任务包补齐,并在 API 层标注 stub。

### C4. 每月1日调度的宿主机制未定义(非阻塞,建议随包裁决)
- **现状**:Flask 项目无调度器;"每月1日调度"无宿主。
- **建议**:本包交付 API 手动触发端点(如 POST /billing/api/generate,参数 period),部署级 cron/APScheduler 另行挂载;调度器选型不阻塞本包编码。

## 已检查、不构成阻塞的项(executor 须知)

### G8 账单周期与抄表周期错位 — 不影响本 Story
- G8 裁决:用量按 C5 期间入账,不强制对齐自然月;**按天折算仅作用于首月房租行**(后置细化)。
- 对 S4-1-1 的结论:本包生成的账单只有房租行,周期即自然月,折算只碰房租——G8 的错位问题发生在水电并入(S4-1-2),本包无需处理。**但 executor 不得把按天折算逻辑泛化到水电/其他行**,那会提前实现 S4-1-2 的裁决并踩 G8 悬置区。

### 租约条款事件 → generateBill 的其余字段 — 够用
- 起租日、月租金、付款日三字段直接支撑 INV-B4 折算与 dueDate 翻译,验收例(15日起租、月租3000 → 3000×16/31)与该字段集自洽;缺的只是 C1 列出的 tenancyId / end_date / active 拉取契约。

### G2(生成后补并入)— 与本包一致
- 裁决"房租先行生成、水电行允许为空"正是本包交付形态:生成事件初始仅含房租行,不是缺口,是设计意图。

### G7(超7天标红)— 与本包无交集
- 新账单 overdueSince 为空;逾期标记属 S4-3-1 行为族,本包状态机只写起点 pending。

## 总裁决
- **C1/C2/C3 为必须澄清项**:C1、C2 是设计文档字段级缺口(事件契约不完整),C3 是任务包边界与纵向闭环的冲突;三者未裁决前 executor 不得开始编码。
- C4 建议随包处理,不阻塞。
- G8/G2/G7 经核对不阻塞本 Story,约束已写入 context.yaml(F18–F20)与 negative_prompts.md。

## 澄清项状态(2026-12-06 更新)

- **C1 ✅ 设计侧已补齐**:C3 战术设计已批准,其「租约条款就绪」事件契约(signContract 同事务发布)携带 tenancyId/endDate/monthlyRent/incrementRate/paymentDay/depositMonths/utilityBearer 等 11 字段,覆盖 ACL 表 1 全部翻译输入;剩余决策:拉取契约(事件投影 vs 查询 API)由人类在 executor 开工前定。
- C2(年递增生效规则)、C3(仓储基础设施交付形态)仍待人类裁决,executor 开工前须定。
