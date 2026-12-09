# Tactical Design: C3 租赁合同上下文(Lease Contract)

- **状态**: 已批准(2026-12-06;A5 已裁决,其余缺口后置)
- **关联战略设计**: docs/ddd/strategy/context-map.md#C3
  - owns: 租约生命周期(签订/到期/终止/违约)、租约条款(租金/递增/付款日/押金月数/水电承担方/维修责任)、押金记录(active/refunded/partial)、退租结算规则(多退少补)
  - 不owns: 账单生成与实收(C4)、房源档案(C1)、租客档案与信用分(C2)
- **依据载荷(白名单)**: D02(租约条款/押金/退租需求)、D03(MVP 租约范围)、D14(contracts 表对照)、D16(tenancy_records 核心来源——A1 已裁决基座)
- **schema 基座**: D16 房间中心;D14 contracts 混表方案仅作对照,不采用
- **聚合内部结构图**: ![C3 聚合 ERD](c3-lease-contract.erd.html)(同目录)

> 术语注记:聚合根命名 **Tenancy(租约)**(D16 基座),D14 称 Contract;「合同/租约」术语统一待 glossary 裁决(context-map §5 C3 名称项)。本设计统一用「租约」指代聚合根,事件名保留「合同已签订」等 D02/D16 既有业务语言。

---

## 聚合

### Tenancy(租约)— 聚合根

一句话:一份租约 = 一个房间 × 一个租客 × 一段期间的条款与生命周期真相;「谁在何时以什么条件租这个房间」的唯一落点。

**不变量**

| # | 不变量 |
|---|---|
| INV-T1 | 条款完备:签订时月租金>0、付款日∈[1,28]、押金月数∈[1,2]、start<end、水电承担方与维修责任必填,缺一即拒绝 |
| INV-T2 | 一房一租:同一房间任一时刻至多一条 active 租约(仓储唯一约束 + 注册服务双保险) |
| INV-T3 | 终态不可逆:active 才可终止/到期;expired/terminated/breached 为终态 |
| INV-T4 | 押金前置:Tenancy 转 active 的同事务必须存在对应 Deposit 且已收取(active) |
| INV-T5 | 递增唯一:月租递增只按条款年递增率自起租周年生效,公式唯一;C4 不得自行解释条款 |
| INV-T6 | 终止留痕:终止/违约必填原因,生效日 ≥ 今日;终止当月按生效日折算 |
| INV-T7 | end_date 权威:「合同已到期」由 end_date 到达触发(每日扫描),不靠人工改状态 |

**命令 → 事件(过去时业务语言)**

| 命令 | 触发来源 | 产出事件 | 守卫 |
|---|---|---|---|
| signContract(roomId, tenantId, terms) | 入住签约(房东) | 合同已签订 / 租约已创建 / 租约条款就绪(→C4) | INV-T1/T2/T4;与 Deposit 创建同事务(R6) |
| terminateContract(reason, effectiveDate) | 房东提前解约 | 合同已终止(→C4 停账) | INV-T3/T6 |
| markBreached(reason) | 违约认定 | 合同已违约(附终止语义给 C4) | INV-T3/T6 |
| expireOn() | 每日扫描 end_date | 合同已到期(→C1 回空闲、→C4 停账) | INV-T3/T7 |

状态机:`active →(到期)→ expired`;`active →(解约)→ terminated`;`active →(违约)→ breached`(后两者终态)。

**关联值对象 / 实体**

- 值对象 **LeaseTerms**:{monthlyRent, incrementRate, paymentDay, depositMonths, utilityBearer, repairResponsibility};签订时一次性冻结,租中不可改(租中改约见缺口 G-C3-3)。
- 值对象 **TermRange**:{start, end};start<end。
- 实体 **TermAmendment**(租中条款变更记录):MVP 不启用,结构预留。

### Deposit(押金)— 聚合根

一句话:一笔押金 = 一条租约的押金事实与退租结算结果;「收了多少、扣了多少、退了多少」的单一真相。

**不变量**

| # | 不变量 |
|---|---|
| INV-D1 | 金额一致:收取金额 = 条款月租 × 押金月数,Decimal 两位(红线 R4) |
| INV-D2 | 状态合法:active 才能结算;refunded 终态不可逆;partial 仅存在于结算后收尾前 |
| INV-D3 | 扣减不超收:累计扣减 ≤ 押金金额;超出部分记 shortfall 转欠租(事件给 C4),不抹零 |
| INV-D4 | 结清唯一:refunded ⇔ 扣减完成且应退金额已退清或依法抵扣;结算结果不可变 |
| INV-D5 | 结算前置:settleCheckout 仅接受对应 Tenancy ∈ {active}(违约终态前仍可结算) |

**命令 → 事件**

| 命令 | 触发来源 | 产出事件 | 守卫 |
|---|---|---|---|
| collectDeposit(tenancyId) | 签约同事务 | 押金已收取 | INV-D1;状态 → active |
| settleCheckout(deductions[]) | 退租结算(房东) | 退租结算已完成 | INV-D3/D5;扣减项来自 C4/C5/C6 事件经 ACL |
| refundDeposit(amount) | 结算后退还 | 押金已退还 / 押金部分已退还 | INV-D2/D4;退清 → refunded |

状态机:`active →(结算扣减)→ partial →(退清)→ refunded`(全额抵扣无应退时直达 refunded)。

扣减项来源(经事件,非直读上游表):C4「账单缺口已识别」未付房租、C5 未结水电(承担方=租客)、C6「维修费用已确认」(承担方=租客)——翻译规则见 §防腐层。

---

## 值对象(不可变,值相等,无身份)

- **Money**:一切金额唯一类型(红线 R4);拒绝负数与超 2 位小数。
- **TenancyId / DepositId / RoomId / TenantId**:强类型 ID,值相等。
- **PaymentDay**:1–28 校验(付款日不得落在无对应日期的月末)。
- **DepositMonths**:1–2 校验(D02;上限可由 settings 调高,见缺口 G-C3-7)。
- **UtilityBearer**:{electricity, water} ∈ {tenant, landlord};与 D16 resource_type 对齐。
- **RepairResponsibility**:{normalWear: landlord, accidentalDamage: tenant} 默认规则 + 条款覆盖。
- **SettlementResult**:{depositAmount, deductionTotal, refundAmount, shortfall};退租结算产出,不可变。

## 领域服务(无状态,跨聚合协调,不持数据)

- **TenancyRegistrationService**:signContract 编排——查一房一租(INV-T2)、同事务创建 Tenancy+Deposit(R6)、发三事件;重复提交以 contractNo 幂等(R5)。
- **DepositSettlementService**:settleCheckout 编排——拉取扣减项(ACL 事件)、调 Deposit.settle + Tenancy 终止**同事务**(R6)、发「退租结算已完成」「押金已退还」「合同已终止」;任一守卫失败整体回滚。
- **RentScheduleCalculator**:纯函数 (LeaseTerms, year, month) → 当月租金(含递增);规则唯一落 C3,供事件快照与 C4 校验。
- **ExpiryScanner**:每日 findExpiringOn → expireOn;到期前 30/7 天事实供 C7 提醒(提醒参数归 C3,投递归 C7)。

## 仓储契约(interface only,禁 ORM;返回领域对象,不暴露 SQL)

```java
interface TenancyRepository {
    Optional<Tenancy> findById(TenancyId id);
    Optional<Tenancy> findActiveByRoom(RoomId roomId);   // INV-T2 一房一租查重
    List<Tenancy>     findActiveAsOf(LocalDate date);     // C4 账单生成投影 + 到期扫描
    List<Tenancy>     findExpiringOn(LocalDate date);     // 每日到期扫描
    void add(Tenancy tenancy);
    void remove(TenancyId id);
}

interface DepositRepository {
    Optional<Deposit> findById(DepositId id);
    Optional<Deposit> findByTenancy(TenancyId tenancyId); // INV-T4 一租一押
    void add(Deposit deposit);
    void remove(DepositId id);
}
```

- 基础设施实现负责持久化/乐观锁;领域层零 ORM import(红线 R2)。
- 写操作幂等(R5):仓储以 (room, active) 唯一约束、contractNo 唯一约束兜底,重复 add 为 no-op。

---

## 事件契约(发布方:C3)— S4-1-1 澄清项 C1 的设计侧回应

### 「租约条款就绪」(LeaseTermsReady)— 发给 C4

发布时机:signContract 同事务(随「合同已签订」「租约已创建」一起,R6)。字段覆盖 c4-billing-payment.md ACL 表 1 全部翻译输入:

| 字段 | 类型 | C4 ACL 表 1 消费点 |
|---|---|---|
| eventId | string | LineSource.sourceEventId 幂等(INV-B7) |
| tenancyId | TenancyId | generateBill(tenancyId, period) |
| roomId | RoomId | 账单房间引用(D16 房间中心) |
| tenantId | TenantId | 账单租客归属(C2 防腐引用) |
| contractNo | string | 展示与对账关联 |
| startDate | date | 首月按天折算:起租日≠1 → Proration(INV-B4) |
| endDate | date(可空) | 终止/到期后停止生成;null=长期租约 |
| monthlyRent | Money | generateBill 房租行全额月租 |
| incrementRate | decimal | 年递增按条款生效(C4 不自行解释) |
| paymentDay | int | 应缴日 = 条款付款日 |
| depositMonths | int | 押金金额基准(月租 × 押金月数) |
| utilityBearer | {electricity, water} | 分项并入过滤:承担方=房东 → 用量事件不并入该账单(转 C8 支出侧) |
| repairResponsibility | object | 结算扣减项归属(维修费谁担) |
| currency | "CNY" | 金额一律 Decimal(R4) |

### 终止类事件(「合同已终止」/「合同已到期」)

- 载荷:tenancyId、effectiveEndDate、reason、eventId。
- C4 翻译:endDate/effectiveEndDate 之后的周期不再生成;当月按终止日折算(ACL 表 1 行 3)。

### 「退租结算已完成」(发给 C4/C8)

- 载荷:settlementId、tenancyId、depositId、deductionTotal、refundAmount、shortfall(>0 时转 C4 账单行/欠租)。

---

## 防腐层(消费 C2 信用、C1 房源、C4/C5/C6 结算料;严禁直写上游表,R1)

| 上游 | 本地模型 | 翻译规则 |
|---|---|---|
| C2 租客档案/信用 | TenantRef(仅 tenantId + 信用分快照) | 不取档案细节;信用分仅签约风控参考,不落租约 |
| C1 房源状态 | RoomRef(roomId) | 签约时校验房源可租;状态变更权在 C1,C3 只触发 |
| C4 账单缺口 / C5 未结水电 / C6 维修费 | 结算扣减项 SettlementDeduction | 只消费「已确认金额」,不消费账单/读数/工单模型;金额 Decimal |

---

## A5 悬置项设计侧建议:「租客信用已更新」发布方

**建议:C2 发布,C4 只供料。**

- 事实归属:信用分(1–5 星)与缴费及时性是 C2 owns(context-map §2.2);C4 owns 账单与实收。C4 若计算并直写信用,租客档案将双源漂移(违反尺子 1 单一真相源)。
- 推荐链路:C4「收款已确认」扩展字段 paidDate(实收日)→ C2 订阅计算缴费及时性 → C2 更新 Tenant 聚合 → C2 发布「租客信用已更新」{tenantId, creditScore, paymentTimeliness, sourceEventId(幂等)}。
- C3 受益:签约风控经 ACL 只读 C2 信用分;发布方唯一,无循环依赖;与 C4 缺口 G9 同批裁决。

---

## 五把尺子自检

| 尺子 | 结论 | 证据 |
|---|---|---|
| 1 单一真相源 | ✓ | 租约条款唯一落 Tenancy(LeaseTerms 冻结);押金事实唯一落 Deposit;账单真相在 C4、水电在 C5——C3 只发事件不代管;信用分归 C2(见 A5 建议);上游一律经事件/ACL,无直写(R1) |
| 2 纵向闭环 | ✓ | 三个功能各自垂直切片:签约(Domain signContract + App + API + Test)、退租结算(Domain settleCheckout + App + Test)、到期/违约(Domain expireOn/markBreached + App 调度 + Test);无横切 |
| 3 体量上限 | ✓ | Tenancy:4 状态、4 命令 ≤ 8;Deposit:3 状态、3 命令;均无需再拆 |
| 4 可验证性 | ✓ | INV-T1:缺付款日/负租金拒绝;INV-T2:同房间第二条 active 签约抛领域异常;INV-T4:押金未收签约回滚;INV-T5:第 13 个月月租=月租×(1+rate);INV-D1:3000×2=6000;INV-D3:扣减 7000 vs 押金 6000 → shortfall 1000;INV-D5:已到期租约结算拒绝 |
| 5 不变量守卫 | ✓ | 全部业务规则在聚合根方法内(守卫抛领域异常);领域服务只编排不持规则;仓储 interface only、Domain 零 ORM import(R2);金额 Decimal(R4);写操作幂等(R5);状态变更与 Outbox 同事务(R6) |

---

## 设计文档缺口(供人类裁决)

| # | 缺口 | 影响 | 倾向 |
|---|---|---|---|
| G-C3-1 | 「合同/租约」术语统一 | 聚合根命名与事件名 | 待 glossary;本稿统一 Tenancy(租约),事件名保留「合同已签订」 |
| G-C3-2 | 违约扣押金上限与欠租转账单事件 | settleCheckout 扣减项来源 | 押金全额抵扣为上限,超出转 shortfall 事件给 C4;细则随 C6 设计 |
| G-C3-3 | 租中改约(租金/条款变更) | LeaseTerms 冻结 vs 变更 | MVP 冻结;adjustTerms 命令 + C4 重算后置 |
| G-C3-4 | 续租(renewLease) | 到期后续约路径 | 后置:复用原条款续签或新签,由人类裁决 |
| G-C3-5 | 合租多租客(D03) | Tenancy 聚合边界 | 账单按租约分账(C4 G10);C3 是否支持多租客租约后置 |
| G-C3-6 | 入住检查/钥匙交接记录归属 | D02 业务流程四步 | 建议 C3 持 CheckIn/CheckOut 记录实体;或归 C1,待裁决 |
| G-C3-7 | 押金月数上限 | INV-T1 的 [1,2] | D02 为 1–2;建议 settings 可调、默认 2、上限 3 |
| G-C3-8 | 「租客信用已更新」发布方 = A5 | 事件契约归属 | 见 §A5 建议(C2 发布),随 C2 战术设计一并裁决 |

---

> 草稿:orchestrator 汇总后交人类裁决;确认后追加 docs/DECISIONS.md。
