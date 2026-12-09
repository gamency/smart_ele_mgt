# Tactical Design: C4 账单与收款上下文(Billing & Payment)

- **状态**: 已批准(2026-12-06;G1/G2/G3/G7 已裁决,G4-G6/G8-G10 后置)
- **关联战略设计**: docs/ddd/strategy/context-map.md#C4
  - owns: 应收账单(每月1日自动生成、月中起租按天折算)、实收确认(收款由房东确认)、逾期标记(超7天标红)、滞纳金计算、收缴率
  - 不owns: 租约条款(C3)、水电用量(C5)、财务报表(C8)
- **依据载荷(白名单)**: D16(rent_bills/payment_records 核心来源)、D14(transactions 对比参考)、D03、D02
- **schema 基座**: D16 房间中心(A1 已裁决);D14 的 transactions 混表方案仅作对照,不采用
- **聚合内部结构图**: ![C4 聚合 ERD](c4-billing-payment.erd.html)(同目录)

---

## 聚合

### RentBill(应收账单)— 聚合根

一句话:一张账单 = 一个租约 × 一个自然月的统一应收(房租+电费+水费+公共分摊+其他),是"该收多少、收了多少、还差多少"的单一真相。

**不变量**

| # | 不变量 |
|---|---|
| INV-B1 | 金额守恒:应收总额 = 各分项之和(房租+水电+公共分摊+滞纳金+其他),Decimal 两位,恒成立 |
| INV-B2 | 实收上限:累计已确认实收 ≤ 应收总额;超出即命令失败,不产生部分超额 |
| INV-B3 | 核销锁定:状态 paid / waived 后拒绝一切收款确认与分项并入 |
| INV-B4 | 非负与折算:所有分项 ≥ 0;月中起租首月房租 = 月租 × 起租天数 ÷ 当月天数(ROUND_HALF_UP) |
| INV-B5 | 逾期边界:逾期只发生在状态 ∈ {pending, partial} 且 now > 应缴日;paid/waived 永不逾期 |
| INV-B6 | 滞纳金基数:只对未付清余额计,每个账单周期最多计一次(重复 applyLateFee 幂等 no-op) |
| INV-B7 | 幂等:generateBill 以 (租约, 账单周期) 唯一;addBillLines 以 sourceEventId 幂等,重复消费同一上游事件不重复加行 |

**命令 → 事件(过去时业务语言)**

| 命令 | 触发来源 | 产出事件 | 守卫 |
|---|---|---|---|
| generateBill(tenancyId, period) | 每月1日调度;C3「租约已创建」「合同已签订」 | 账单已生成 | INV-B7;起租非1日 → 首月按天折算(INV-B4) |
| addBillLines(lines[]) | C5「用量已计算」/ C9「分摊已计算」(经 ACL 翻译) | 水电已并入账单 / 公共分摊已并入账单 | INV-B1/B3/B7;仅未核销账单接受 |
| applyPayment(paymentId, amount) | 房东确认实收(与 PaymentRecord 确认同事务) | 账单已结清(付清时;「收款已确认」由 PaymentRecord 发) | INV-B2/B3 |
| markOverdue() | 每日调度:应缴日过且未付清 | 租金已逾期 | INV-B5 |
| applyLateFee() | 逾期后按账单周期调度 | 滞纳金已产生 | INV-B6;滞纳金作为新分项入账 |
| waiveBill(reason, approver) | 房东减免 | 账单已减免 | INV-B3;仅 pending/partial 可减免,原因必填 |
| (月末只读投影,无命令) | 周期结束未付清 | 账单缺口已识别 | 只投影不改状态,归 C4 发件、C8 收件 |

状态机:`pending →(部分实收)→ partial →(付清)→ paid`;`pending/partial →(减免)→ waived`。
逾期标记是 pending/partial 上的附加事实(overdueSince + 标红标记),不新增状态(见缺口 G7)。

**关联值对象 / 实体**

- 实体 **BillLine**(账单分项):lineNo(账单内身份)、kind(房租/电费/水费/公共分摊/滞纳金/其他)、amount(Money)、LineSource(来源上下文+事件ID,幂等键)。生成时写房租行;水电/公共分摊/滞纳金行由并入命令追加;账单内**只增不改**。
- 快照字段:tenancyId(租约引用,真相在 C3)、period(BillPeriod)、dueDate(应缴日,来自 C3 条款付款日)、rentProration(仅首月)。

### PaymentRecord(实收确认)— 聚合根

一句话:一笔钱的实收事实;只有房东确认后才算数,确认动作同时把金额应用到账单(跨聚合同事务)。

**不变量**

| # | 不变量 |
|---|---|
| INV-P1 | 金额合法:金额 > 0,Decimal 两位;支付方式 ∈ {现金, 转账, 微信} |
| INV-P2 | 确认前置:待确认记录不可被账单应用;只有 confirmed 记录可被 applyPayment 消费 |
| INV-P3 | 不可变:confirmed 后金额/方式/账单归属不可改;纠错只能走 voidPayment |
| INV-P4 | 单一账单:一笔实收只归属一条账单(不跨账单拆分;合租按租约分账) |
| INV-P5 | 作废留痕:voided 必带原因与操作人;作废时账单侧实收累计同步回滚(同事务) |

**命令 → 事件**

| 命令 | 产出事件 | 守卫 |
|---|---|---|
| submitPayment(amount, method, voucherRef) | 收款已登记 | INV-P1;状态 → pending |
| confirmPayment(billId) | 收款已确认 | INV-P2/P3/P4;委托 RentBill.applyPayment 守卫 INV-B2,超额整体失败 |
| voidPayment(reason, operator) | 收款已作废 | INV-P5;账单累计回滚 |

状态机:`pending → confirmed → voided`(confirmed/voided 终态)。

---

## 值对象(不可变,值相等,无身份)

- **Money**:一切金额的唯一类型(红线 R4);构造拒绝负数与超2位小数;算术返回新实例。
- **BillPeriod**:(year, month)自然月;值相等;periodOf(date) 工厂。
- **PaymentMethod**:{cash, transfer, wechat};枚举值对象,携带展示名。
- **Proration**(按天折算):{days, daysInMonth, monthlyRent, amount};amount = 月租 × days ÷ daysInMonth(ROUND_HALF_UP);仅起租月非1日时存在。
- **LineSource**:{sourceContext, sourceEventId};幂等键,值相等。
- **LateFeeResult**:{base, rate, minimum, amount};amount = max(base × rate, minimum)。

## 领域服务(无状态,跨聚合协调,不持数据)

- **BillGenerationService**:每月1日调度 → 经 ACL 拉取 C3 active 租约 → 对每个 (租约, 自然月) 调 generateBill;月中起租首月按天折算;租约终止当月折算至终止日,之后周期不再生成。
- **PaymentConfirmationService**:confirmPayment 编排——PaymentRecord 确认 + RentBill.applyPayment **同事务**(红线 R6:状态变更与 Outbox 事件同事务);任一守卫失败整体回滚。
- **LateFeePolicy**:纯函数 (未付清余额, 逾期月数, 费率, 最低额) → LateFeeResult;费率/最低额取自系统设置,不硬编码在聚合内。
- **OverdueScanner**:每日 findOverdueAsOf → markOverdue;逾期 ≥7 天置"标红"展示标记(逾期事实与展示标记分离)。

## 仓储契约(interface only,禁 ORM;返回领域对象,不暴露 SQL)

```java
interface RentBillRepository {
    Optional<RentBill> findById(BillId id);
    Optional<RentBill> findByTenancyAndPeriod(TenancyId tenancyId, BillPeriod period); // INV-B7 幂等查重
    List<RentBill> findOverdueAsOf(LocalDate cutoff);   // 每日逾期扫描
    List<RentBill> findByPeriod(BillPeriod period);     // 月末缺口投影
    void add(RentBill bill);
    void remove(BillId id);
}

interface PaymentRecordRepository {
    Optional<PaymentRecord> findById(PaymentRecordId id);
    List<PaymentRecord> findByBill(BillId billId);
    List<PaymentRecord> findUnconfirmed();               // 房东待确认队列
    void add(PaymentRecord record);
    void remove(PaymentRecordId id);
}
```

- 基础设施实现负责持久化/乐观锁;领域层零 ORM import(红线 R2)。
- 写操作幂等(红线 R5):仓储以 (tenancyId, period) 唯一约束、sourceEventId 唯一约束兜底,重复 add 为 no-op。

## 防腐层(消费 C3 / C5 / C9;严禁直写上游表,红线 R1)

**表 1 — C3 租约条款 → C4 账单参数**

| 上游(C3) | 本地(C4) | 翻译规则 |
|---|---|---|
| 「租约已创建」「合同已签订」(起租日/月租金/递增率/付款日) | generateBill(首期) | 起租日≠1日 → 首月按天折算;应缴日 = 条款付款日 |
| 每月1日调度(active 租约) | generateBill(自然月) | 全额月租;年递增按条款生效 |
| 「租约已终止」「合同已到期」 | 停止后续生成 + 当月折算至终止日 | end_date 之后的周期不再生成;退租结算由 C3 主导,C4 只停账 |
| 租约条款(水电承担方) | 分项并入过滤 | 承担方=房东时,用量事件不并入该账单(转 C8 支出侧) |

**表 2 — C5 用量事件 → 账单分项**

| 上游(C5) | 本地(C4) | 翻译规则 |
|---|---|---|
| 「用量已计算」(resource_type=电/水, 用量, 单价, 期间) | addBillLines(水电行) | 金额 = 用量 × 单价;按 resource_type 映射电费/水费行;LineSource = 事件ID 幂等 |
| 读数"待抄表" | 不并入 | 水电行留空,账单(房租)先行;缺口由「账单缺口已识别」暴露 |
| 「电表已更换」 | 换表期间用量分段 | 期间连续性由 C5 保证,C4 按事件分段接收 |

**表 3 — C9 公共支出 → 账单分项**

| 上游(C9) | 本地(C4) | 翻译规则 |
|---|---|---|
| 「分摊已计算」(房间分摊额, 期间) | addBillLines(公共分摊行) | 分摊额直接入账;LineSource 幂等 |

C4 只消费"已计算金额",不消费读数/用量模型本身;上游模型变更被翻译表隔离。账单侧不引用 C5/C9 任何表结构。

---

## 五把尺子自检

| 尺子 | 结论 | 证据 |
|---|---|---|
| 1 单一真相源 | ✓ | 应收金额唯一落 RentBill(分项+总额守恒 INV-B1);实收事实唯一落 PaymentRecord(账单只存累计 applied,不存收款明细);租约条款真相在 C3、用量真相在 C5、分摊真相在 C9,均经事件/ACL 流入快照;C8 只读投影,不入账 |
| 2 纵向闭环 | ✓ | 三个功能各自垂直切片:账单生成(Domain generateBill + App 调度 + API + Test)、收款确认(Domain confirmPayment + App + API + Test)、逾期/滞纳金(Domain markOverdue/applyLateFee + App 调度 + Test);无"本 sprint 只做仓储"横切 |
| 3 体量上限 | ✓ | RentBill:4 状态、6 命令(generateBill/addBillLines/applyPayment/markOverdue/applyLateFee/waiveBill)≤ 8;PaymentRecord:3 状态、3 命令;均无需再拆 |
| 4 可验证性 | ✓ | INV-B1:sum(lines) == total;INV-B2:applyPayment(超额)抛领域异常;INV-B4:起租15日月租3000 → 3000×16/31;INV-B5:dueDate+1 逾期、paid 后 markOverdue no-op;INV-B6:未付清100 → 滞纳金10(最低)、1000 → 50(5%);INV-B7:重复 sourceEventId 只加一行;INV-P1:负金额拒绝;INV-P4:跨账单确认拒绝;INV-P5:作废后 applied 回滚 |
| 5 不变量守卫 | ✓ | 全部业务规则在聚合根方法内(守卫抛领域异常);领域服务只编排不持规则;仓储 interface only,Domain 层零 ORM import(R2);金额 Decimal(R4);写操作幂等(R5);状态变更与 Outbox 同事务(R6) |

---

## 设计文档缺口(供人类裁决)

| # | 缺口 | 影响 | 裁决/倾向 |
|---|---|---|---|
| G1 | 滞纳金计收口径 | INV-B6 实现 | **已裁决(2026-12-06):按月计·全额基数**——按逾期自然月、对未付清全额(房租+水电)计,不足最低额按最低额;费率入 settings 可调 |
| G2 | 水电并入时点 | addBillLines 语义 | **已裁决(2026-12-06):生成后补并入**——房租先行生成,水电/公共分摊经事件补并入;首版水电未接入时允许水电行为空 |
| G3 | 在线支付是否接入 MVP | submitPayment 通道 | **已裁决(2026-12-06):不进 MVP**——MVP 仅"房东确认"线下通道;微信支付网关(ACL+回调幂等)后置 |
| G4 | 一笔实收跨多账单 | PaymentRecord 边界 | 维持"一笔一账";如需代收,后置为"预收单"新聚合(后置) |
| G5 | 减免(waive)权限 | waiveBill 守卫 | 单房东操作 + 原因必填;审批流后置(后置) |
| G6 | 收款作废后的退款 | voidPayment 下游 | 作废只回滚账单累计;退款动作归 C8/线下(后置) |
| G7 | 逾期标红阈值 | markOverdue 展示标记 | **已裁决(2026-12-06):超7天标红**——逾期事实 = 应缴日+1;标红 = 逾期 ≥7 天;1/3/7 天提醒梯度归 C7 通知上下文消费 |
| G8 | 账单周期与抄表周期错位 | Proration 与分项期间 | 用量按 C5 期间入账,不强制对齐自然月;按天折算仅作用于首月房租行(后置细化) |
| G9 | A5 悬而未决:「租客信用已更新」发布方 | 事件契约 | 随 A5 一并裁决(战术设计 C2/C4 时);本设计按"字段足够"设计 |
| G10 | 合租多租客拆账粒度 | RentBill 边界 | 账单 = 租约 × 自然月;多租客拆账后置 |

---

> 已批准:orchestrator 已追加 docs/DECISIONS.md 并更新 state.md。
