# Tactical Design: C5 抄表与计费上下文(Metering & Billing)

- **状态**: 已批准(2026-12-06;G1/A6 已裁决,G2-G7 后置)
- **关联战略设计**: docs/ddd/strategy/context-map.md#C5
  - owns: 表计档案(机械/数码、resource_type 多态)、抄表读数(manual/ai 来源、置信度、离线批次)、用量计算(当前-上次)、供电局核销(外部数据防腐)、估算兜底("待抄表"不生成账单)
  - 不owns: 房租账单(C4)、租金条款(C3)、财务对账报表(C8)
- **依据载荷(白名单)**: D19 / D20 / D24(现有电费系统延续)、D16(resource_type 多态计费)、c4-billing-payment.md(已批准,事件契约对齐)
- **定位**: 现有电费系统的直接延续——上游 rooms/power_company_daily 为 Conformist 外部系统,本上下文以防腐层消费;抄表→读数→用量→核销闭环,对外只发「用量已计算」给 C4
- **聚合内部结构图**: ![C5 聚合 ERD](c5-metering-billing.erd.html)(同目录)

---

## 聚合

### Meter(表计档案)— 聚合根

一句话:一个物理表计(电/水,机械/数码)绑定一个房间,持有读数水位,是抄表与用量的锚点;换表分段不漏计费。

**不变量**

| # | 不变量 |
|---|---|
| INV-M1 | 一表一房:表计唯一绑定房间;同房间同 resource_type 至多一个 active 表计(电表+水表并存合法) |
| INV-M2 | 类型合法:resourceType ∈ {electric, cold_water, hot_water}(D16 字典);meterType ∈ {mechanical, digital}(D24 rooms 扩展) |
| INV-M3 | 水位单调不减:applyConfirmedReading 拒绝低于当前水位的读数(倒拨 = 漏抄/偷电信号,转对账告警,不静默接受) |
| INV-M4 | 换表连续:registerMeterReplacement 冻结旧表 finalReading,新表 initialReading = finalReading;换表期间用量分段,「电表已更换」携带新旧读数 |
| INV-M5 | 退役即封:replaced 状态表计拒绝一切读数命令 |

**命令 → 事件(过去时业务语言)**

| 命令 | 触发来源 | 产出事件 | 守卫 |
|---|---|---|---|
| registerMeter(roomId, resourceType, meterType, initialReading) | 房间装表 | 表计已建档 | INV-M1/M2 |
| configureMeterType(meterId, meterType) | 房间管理页(D24) | 表计类型已配置 | INV-M2;仅 active 表计 |
| registerMeterReplacement(oldMeterId, newMeterId, finalReading) | 换表 | 电表已更换 | INV-M3/M4;新表已建档为前提 |
| applyConfirmedReading(reading) | ReadingConfirmationService 同事务调用 | (水位推进,无独立事件;「读数已确认」由 MeterReading 发) | INV-M3/M5 |

**关联值对象 / 实体**

- 实体 **MeterReplacement**(换表记录):oldMeterId / newMeterId / finalReading / initialReading / replacedAt(对应 D16 meter_replacements、D19 meter_changes)。
- 快照字段:roomId(房间引用,真相在现有电费系统 rooms)、resourceType、meterType、currentReading(水位)。

### MeterReading(抄表读数)— 聚合根

一句话:一次抄表读数的事实(来源 manual/ai、置信度、照片、离线批次);确认前可修正,确认后不可变;确认后推进表计水位。

**不变量**

| # | 不变量 |
|---|---|
| INV-R1 | 读数唯一:(meterId, readDate, timeLabel) 至多一条读数——漏抄允许、重复拒绝(D24:无 point_id 外键,用 read_date+time_label 自然标记时段) |
| INV-R2 | 来源永久:source ∈ {manual, ai} 确认后不改;修正只改数值,source/confidence/photo 保留供审计(D24:人工录入不可被 AI 覆盖) |
| INV-R3 | 置信门槛:ai 来源读数 confidence < 复核阈值(0.90)不得确认,必须人工复核(D24 复核页) |
| INV-R4 | 确认后不可变:数值/来源/日期不可改;纠错仅限未确认状态 |
| INV-R5 | 读数合法:数值 ≥ 0;对照表计水位校验倒拨(规则在 Meter INV-M3,由确认服务在同事务执行) |

**命令 → 事件(过去时业务语言)**

| 命令 | 触发来源 | 产出事件 | 守卫 |
|---|---|---|---|
| captureOffline(meterId, photoPath, readDate, timeLabel, batchId) | 现场离线拍照(D24) | 读数已离线采集 | INV-R1;状态 → awaiting_sync |
| syncBatch(batchId, ocrResults[]) | 回屋同步(D24 batch_sync) | 同步批次已提交 | OCR 结果落 ai 读数(source=ai, confidence);失败项留人工 |
| recordManual(meterId, reading, readDate, timeLabel, recordedBy) | 当场手动输入(D24 手动优先) | 读数已录入 + OCR已跳过 | INV-R1/R2;不调用 OCR(成本审计事件) |
| skipOCR(readingId, reason) | 同步时识别失败转手动 | OCR已跳过 | 仅 awaiting_sync/pending_review |
| correctReading(readingId, newValue) | 复核页修正(D24) | (不发事件;确认时随「读数已确认」落账) | INV-R2/R4;仅未确认状态 |
| confirmReading(readingId, confirmedBy) | 复核页确认 | 读数已确认 | INV-R3/R4/R5;委托 Meter 推进水位(同事务) |

状态机:`awaiting_sync →(syncBatch)→ pending_review →(confirmReading)→ confirmed`;`recordManual` 直接进 pending_review。

### Usage(用量计算)— 聚合根

一句话:一个表计 × 一个自然月的用量事实(当前读数 − 上次读数);读数缺失时估算兜底并标"待抄表",是「用量已计算」事件的唯一来源。

**不变量**

| # | 不变量 |
|---|---|
| INV-U1 | 用量非负:usage = currentReading − previousReading ≥ 0;负用量(倒拨/换表未分段)拒绝计算,转对账告警 |
| INV-U2 | 待抄表兜底:周期内无确认读数 → 停留 pending,不生成用量、不发「用量已计算」(D16:读数为空标"待抄表"不生成账单);估算命令生成估算用量并标 isEstimated + estimationNote(D20) |
| INV-U3 | 估算不进账:估算用量只服务统计与日度对账基数,不发往 C4;表计水位以上次确认读数为准,估算不推进水位 |
| INV-U4 | 单价快照:unitPrice 取自 rooms 电价/水价(D19),计算时快照入用量记录,后续调价不改历史用量 |

**命令 → 事件(过去时业务语言)**

| 命令 | 触发来源 | 产出事件 | 守卫 |
|---|---|---|---|
| calculate(meterId, period) | 「读数已确认」后自动(UsageCalculationService) | 用量已计算 | INV-U1/U4;previous = 周期开始前最近确认读数,换表分段(INV-M4) |
| generateEstimation(meterId, period, basis) | 周期结束扫描无确认读数 | 估算数据已生成 | INV-U2/U3;basis = 历史日均/同时段读数,带 estimationNote |
| (只读投影,无命令) | 周期结束 | (daily_stats 为派生投影,真相在 meter_readings+usage,不建聚合) | — |

状态机:`pending(待抄表) →(calculate)→ calculated`;`pending →(generateEstimation)→ estimated`。

### PowerCompanyDaily(供电局每日核销)— 聚合根

一句话:供电局 APP 取回的整栋每日总度数的外部事实;经容差核销各户合计,异常只告警不动钱(现有对账逻辑 D19/D20 复用不动,D24)。

**不变量**

| # | 不变量 |
|---|---|
| INV-E1 | 一日一条:recordDate 唯一,一天至多一条供电局度数(D20 唯一索引) |
| INV-E2 | 容差判定:系统合计 ≥ 供电局 − 容差(0.01 度)→ 正常(公共用电);系统合计 < 供电局 − 容差 → 异常(漏抄/偷电);未录入 → 等待(D19/D20 四步对账) |
| INV-E3 | 只告警不动钱:核销结果不修改任何用量/读数/账单金额,只发事件 |

**命令 → 事件(过去时业务语言)**

| 命令 | 触发来源 | 产出事件 | 守卫 |
|---|---|---|---|
| registerDaily(recordDate, totalDegree, sourceApp) | 供电局 APP 人工取数录入 | 供电局度数已录入 | INV-E1 |
| reconcile(roomSum, tolerance) | 每日对账调度(ReconciliationService) | 核销已确认(正常)/ 对账异常已告警(异常) | INV-E2/E3;容差 −0.01 度 |

状态机:`awaiting(未录入) →(registerDaily)→ recorded →(reconcile)→ reconciled / alerted`。

---

## 值对象(不可变,值相等,无身份)

- **ResourceType**:{electric, cold_water, hot_water}(D16 resource_types 字典)。
- **MeterType**:{mechanical, digital}(D24 rooms.meter_type)。
- **ReadingSource**:{manual, ai};**ReadingConfidence**:0.0–1.0,仅 ai 读数携带。
- **TimeLabel**:{morning, evening, 空};与 readDate 组合成 **ReadingDate**(D24 自然键,INV-R1)。
- **UsageAmount**:用量值(kwh/吨),非负;用量非金额,不适用 R4,但与 Money 严格区分。
- **UnitPrice**:单价快照,Decimal 两位(R4);**Tolerance**:容差 0.01 度(D19/D20)。
- **UsagePeriod**:(year, month)自然月,与 C4 BillPeriod 同构值相等。
- **MeterReplacement**:{oldMeterId, newMeterId, finalReading, initialReading, replacedAt}。

## 领域服务(无状态,跨聚合协调,不持数据)

- **ReadingConfirmationService**:confirmReading 编排——MeterReading 确认 + Meter.applyConfirmedReading **同事务**(R6);任一守卫失败整体回滚;倒拨读数转对账信号。
- **UsageCalculationService**:监听「读数已确认」→ 对该表计当前 UsagePeriod 调 calculate;监听「电表已更换」→ 新周期从 initialReading 起算分段。
- **EstimationService**:周期结束扫描 findPendingEstimate → generateEstimation(依据历史日均);估算行只进统计/对账基数(INV-U3)。
- **ReconciliationService**:每日拉各户当日用量合计 → PowerCompanyDaily.reconcile;异常发「对账异常已告警」,不动钱(INV-E3)。

## 仓储契约(interface only,禁 ORM;返回领域对象,不暴露 SQL)

```java
interface MeterRepository {
    Optional<Meter> findById(MeterId id);
    Optional<Meter> findActiveByRoomAndResource(RoomId roomId, ResourceType resourceType); // INV-M1
    List<Meter> findAllActive();
    void add(Meter meter);
    void remove(MeterId id);
}

interface MeterReadingRepository {
    Optional<MeterReading> findById(ReadingId id);
    Optional<MeterReading> findByMeterAndDate(MeterId meterId, ReadingDate date); // INV-R1 查重
    List<MeterReading> findByBatch(BatchId batchId);       // 批次追溯(D24 batch_id)
    List<MeterReading> findAwaitingSync();                 // 离线待同步
    List<MeterReading> findUnconfirmed();                 // 复核队列
    void add(MeterReading reading);
    void remove(ReadingId id);
}

interface UsageRepository {
    Optional<Usage> findByMeterAndPeriod(MeterId meterId, UsagePeriod period);
    List<Usage> findByPeriod(UsagePeriod period);          // 出账/对账基数
    List<Usage> findPendingEstimate(UsagePeriod period);   // 待抄表兜底扫描
    void add(Usage usage);
    void remove(UsageId id);
}

interface PowerCompanyDailyRepository {
    Optional<PowerCompanyDaily> findByDate(LocalDate date);          // INV-E1
    List<PowerCompanyDaily> findRecordedUnreconciledAsOf(LocalDate date); // 每日对账扫描
    void add(PowerCompanyDaily daily);
    void remove(DailyId id);
}
```

- 基础设施实现负责持久化/乐观锁;领域层零 ORM import(R2)。
- 幂等(R5):meter_readings 以 (meter_id, read_date, time_label) 唯一约束;usage 以 (meter_id, period) 唯一;事件以 eventId 幂等发布(Outbox)。

## 防腐层

**表 1 — 现有电费系统 rooms 表 → 本地表计/用量(上游 Conformist,严禁直写 R1)**

| 上游(现有系统) | 本地(C5) | 翻译规则 |
|---|---|---|
| rooms(楼层/名称/电价/状态/cost_owner,D16 扩展 meter_type/last_reading) | Meter.roomId 引用 + Usage.unitPrice 快照 | 房间档案真相在 rooms,本地只引用不复制;电价取 rooms.电价快照入用量(INV-U4) |
| meter_points 七时间点(D19) | TimeLabel{早/晚} | 抄表时段简化为日期+时段标签,允许漏抄(D24) |
| change_logs 字段级审计 | Outbox 事件 + 读数审计字段 | 审计入事件/快照,不建 ChangeLog 聚合 |

**表 2 — 供电局外部数据(APP 取数)→ PowerCompanyDaily**

| 上游 | 本地 | 翻译规则 |
|---|---|---|
| 供电局 APP 整栋每日总度数(人工录入) | registerDaily(recordDate, totalDegree) | D24:power_company_daily 对账逻辑完全不动;容差 −0.01 度(INV-E2) |
| 各户用量合计(派生自 meter_readings) | reconcile(roomSum) | 正常=系统≥供电局(公共用电);异常=系统<供电局(漏抄);未录入=等待 |

**表 3 — C5 → C4「用量已计算」事件契约(对齐 c4-billing-payment.md ACL 表 2)**

| 上游(C5 事件) | 下游(C4) | 翻译规则 |
|---|---|---|
| 「用量已计算」{resourceType, 用量, 单价, 期间, meterId, roomId, eventId} | addBillLines(水电行) | 金额 = 用量 × 单价(C4 侧计算);resourceType 映射 electric→电费行、cold_water/hot_water→水费行;LineSource.sourceEventId = eventId 幂等(C4 INV-B7) |
| 读数"待抄表"(Usage 停留 pending) | 不并入 | 水电行留空,账单(房租)先行;缺口由 C4「账单缺口已识别」暴露 |
| 「电表已更换」{oldMeterId, newMeterId, finalReading, initialReading} | 换表期间用量分段 | 期间连续性由 C5 保证,C4 按事件分段接收 |
| 「估算数据已生成」 | 不发往 C4 | 估算不进账单(INV-U3);仅统计/对账侧 |

事件 payload(与 C4 addBillLines 契约逐字段对齐):

```json
{
  "eventId": "uuid — 幂等键, C4 LineSource.sourceEventId",
  "occurredAt": "ISO-8601",
  "meterId": 12,
  "roomId": 3,
  "resourceType": "electric | cold_water | hot_water",
  "period": { "year": 2026, "month": 11 },
  "usage": { "value": 123.45, "unit": "kwh | ton" },
  "unitPrice": { "value": 0.62, "currency": "CNY" }
}
```

对齐要点:① eventId 即 C4 的 sourceEventId 幂等键,重复消费不重复加行;② 用量按 C5 期间入账、不强制对齐自然月(对应 C4 缺口 G8);③ 估算不发此事件;④ C4 不引用 C5 任何表结构,双向只走事件(R1)。

---

## 五把尺子自检

| 尺子 | 结论 | 证据 |
|---|---|---|
| 1 单一真相源 | ✓ | 表计水位唯一落 Meter(INV-M3);读数事实唯一落 MeterReading(INV-R2);用量唯一落 Usage(meter×period);供电局度数唯一落 PowerCompanyDaily(INV-E1);房间档案在现有系统只读引用;daily_stats 为派生投影不建聚合;C4 只消费事件不引用 C5 表 |
| 2 纵向闭环 | ✓ | 抄表录入闭环(Domain captureOffline/syncBatch/confirmReading + App 离线拍照/同步 + API batch_sync/confirm_batch + Test);用量出账闭环(Domain calculate + App 调度 + 事件 + Test);对账核销闭环(Domain registerDaily/reconcile + App 录入页 + Test);无横切 |
| 3 体量上限 | ✓ | Meter 3 状态 4 命令;MeterReading 3 状态 6 命令;Usage 3 状态 2 命令;PowerCompanyDaily 4 状态 2 命令;均 ≤ 8 命令、≤ 12 状态,无需再拆 |
| 4 可验证性 | ✓ | INV-M1:同房间同类型二次 registerMeter 拒绝;INV-M3:倒拨读数 confirmReading 抛领域异常;INV-R1:(meter, date, label) 重复 capture 拒绝;INV-R2:确认后 correctReading 拒绝、source 不变;INV-R3:confidence=0.85 的 ai 读数 confirmReading 拒绝;INV-U1:负用量 calculate 拒绝;INV-U2:周期内无确认读数不发「用量已计算」;INV-E2:合计 99.0 vs 供电局 100.0(差 1.0 > 0.01)→ 对账异常已告警、差 0.005 → 核销已确认 |
| 5 不变量守卫 | ✓ | 全部规则在聚合根方法内(守卫抛领域异常);领域服务只编排(ReadingConfirmationService/UsageCalculationService/EstimationService/ReconciliationService);仓储 interface only,Domain 零 ORM(R2);单价/金额 Decimal(R4);写操作幂等(R5);状态变更与 Outbox 事件同事务(R6) |

---

## A6 术语裁决建议:「供电局核销」vs「财务对账」

「对账」一词在两处指两件不同的事,建议按**对象与动作**拆分命名:

| 语境 | 现名(分裂) | 建议定名 | 英文 | 动作性质 |
|---|---|---|---|---|
| C5 抄表与计费 | 供电局对账 / 供电局核销 | **供电局核销**(度数核销) | supply verification | 外部度数核对,容差判定,**只告警不动钱**(INV-E3) |
| C8 财务对账与统计 | 财务对账 | **财务对账**(账务核对) | book reconciliation | 应收 vs 实收缺口分析,产生缺口事实 |

裁决建议:
1. **保留「核销」于 C5**:与现有生产系统(D19/D20 reconciliation 页)术语连续,Conformist 不改名;glossary 加注「核销 = 度数核对,非资金核销/坏账核销」消除金融歧义。
2. **「对账」专属 C8**:凡涉及 rent_bills vs payment_records 的应收实收核对,一律称「财务对账」;C5 的对账动作一律称「核销」。
3. **事件名已按拆分定稿**:「供电局度数已录入」「核销已确认」「对账异常已告警」归 C5;「账单缺口已识别」「收支已入账」归 C4/C8——事件名即术语裁决的执行层。
4. 若人类仍嫌「核销」歧义,C5 备选名「供电局度数核对」,事件名「对账异常已告警」相应改「核销异常已告警」(改动仅涉 C5 内部命名,不影响 C4 契约)。

---

## 设计文档缺口(供人类裁决)

| # | 缺口 | 影响 | 裁决/倾向 |
|---|---|---|---|
| G1 | PowerCompanyDaily 是否独立聚合(本设计第四聚合) | 对账核销归属 | 倾向独立:生命周期/不变量与用量分离,避免 Usage 超体量;若否决则并入 Usage(代价:Usage 需持日度外部度数,体量上升) |
| G2 | 复核阈值 0.90 与估算依据(历史日均/同时段) | INV-R3 / generateEstimation | 阈值入系统设置可调;估算算法细节后置(统计侧) |
| G3 | 换表期间跨周期用量分段边界 | INV-M4 / C4 分段接收 | 换表当月分段:旧表计周期止于 finalReading、新表计周期起于 initialReading;跨月换表按日期切分(后置细化) |
| G4 | 热水计费是否进 MVP | ResourceType 字典 | D16 字典含 hot_water;MVP 可先 electric+cold_water,字典保留扩展位 |
| G5 | 倒拨读数(负用量)的处置 | INV-M3/U1 | 拒绝计算 + 转「对账异常已告警」;是否允许人工强制确认(异常放行)后置 |
| G6 | 估算数据是否允许事后冲正 | INV-U3 | 估算只进统计;冲正重算走新估算事件(幂等),后置 |
| G7 | daily_stats 派生投影的刷新时机 | 统计侧 | 读数确认/估算生成后异步刷新;投影丢失可重建(真相在读数+用量) |
| G8 | A6 术语拆分定稿 | glossary | 见上节裁决建议,待人类确认 |

---

> 草稿:本设计未确认,确认前不追加 docs/DECISIONS.md;A6 术语项随本设计提交裁决。
