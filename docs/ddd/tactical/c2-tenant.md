# Tactical Design: C2 租客上下文(Tenant)

- **状态**: 草稿
- **关联战略设计**: docs/ddd/strategy/context-map.md#C2
  - owns: 租客档案(姓名/电话/身份证脱敏)、分类、信用评分(1-5星)、缴费及时性、紧急联系人
  - 不owns: 租约条款(C3)、账单与实收(C4)
- **依据载荷(白名单)**: D03(租客 MVP 范围)、D14(tenants 表对照)、D02(信用/缴费及时性需求)、D16(A1 房间中心基座)
- **schema 基座**: D16 房间中心;D14 tenants 表仅作字段对照,不采用其混表方案
- **聚合内部结构图**: ![C2 聚合 ERD](c2-tenant.erd.html)(同目录)

> 术语注记:A5 已裁决(context-map §5;c3/c4 设计侧回应)——「租客信用已更新」**由 C2 发布**,C4 只供料(扩展 paidDate)。本设计按该裁决落地。

---

## 聚合

### Tenant(租客档案)— 聚合根

一句话:一个租客档案 = 身份与联系方式 + 信用与缴费及时性事实的唯一落点;「这个租客是谁、信用如何」的单一真相(D14 tenants / D03 租客管理)。

**不变量**

| # | 不变量 |
|---|---|
| INV-TN1 | 必填完备:registerTenant 拒绝姓名空/电话格式非法;身份证可选(缺省允许,D03) |
| INV-TN2 | 脱敏纪律:聚合状态与一切事件载荷只含脱敏身份证值;明文密文与证件照以加密资产引用存在,不进状态机、不出上下文(D14 安全) |
| INV-TN3 | 手机号唯一:建档查重 + 仓储唯一约束双保险,重复建档抛领域异常 |
| INV-TN4 | 取值域:creditScore ∈ {1..5} 离散星;paymentTimeliness ∈ [0,1] 两位小数 |
| INV-TN5 | 样本不足不重算:窗口内评估数 < minSamples(settings) 时保持原及时性,防新租客抖动 |
| INV-TN6 | 信用更新幂等:同一 sourceEventId 重复消费为 no-op(红线 R5);重算与事件发布同事务(R6) |
| INV-TN7 | 档案与租约分离:Tenant 不持有租约清单(真相在 C3);C3 经 ACL 只取 tenantId + 信用分快照 |
| INV-TN8 | 归档终态:archived 后拒绝 registerTenant/updateProfile/archiveTenant;收款事件到达已归档档案按上游异常记日志,不更新信用 |

**命令 → 事件(过去时业务语言)**

| 命令 | 触发来源 | 产出事件 | 守卫 |
|---|---|---|---|
| registerTenant(profile) | 房东建档 | 租客档案已建档 | INV-TN1/TN2/TN3;建档默认信用 3 星(中性,首笔收款后按规则重算) |
| updateProfile(fields) | 房东维护 | 租客档案已更新 | INV-TN2/TN8;仅 active 可改 |
| archiveTenant(reason) | 退租归档(D03 保留租客历史) | 租客档案已归档 | INV-TN8;档案保留可查,不物理删除 |
| ingestPaymentConfirmed(paymentConfirmed) | 订阅 C4「收款已确认」(带 paidDate) | (内部重算)→ 租客信用已更新 | INV-TN4/TN5/TN6/TN8;经 CreditRecalcService 编排,同事务(R6) |

状态机:`active →(退租归档)→ archived`(终态,历史保留)。**无删除命令**——D03 保留租客历史。

**信用评分机制(设计;阈值入 settings,不硬编码)**

链路(A5 裁决):C4「收款已确认」扩展 paidDate(实收日)→ C2 订阅 → 逐笔评估 → 重算缴费及时性 → 映射信用星 → 发布「租客信用已更新」。

1. **逐笔评估** PaymentAssessment:{dueDate(账单应缴日,来自 C4 事件)、paidDate(实收日)、daysLate = max(0, paidDate − dueDate)、timely = (daysLate == 0)};评估结果追加进聚合内 PaymentHistory(有界窗口,默认 12 期,settings 可调)。
2. **缴费及时性** = 窗口内 timely 数 ÷ 总评估数(两位小数);总评估数 < minSamples(默认 3)→ 保持原值(INV-TN5)。
3. **信用分映射**(分档阈值默认值入 settings,可调):
   - timeliness ≥ 0.95 → 5 星;≥ 0.85 → 4 星;≥ 0.70 → 3 星;≥ 0.50 → 2 星;< 0.50 → 1 星
4. **事件降噪**:仅当 creditScore 或 paymentTimeliness 实际变化时才发布「租客信用已更新」;建档默认 3 星,样本达标或参数变更时才重算。

**关联值对象 / 实体**

- 值对象 **Profile**:{name, phone, maskedIdNumber, category, emergencyContact, employer(可选,D14 工作单位)}
- 值对象 **PaymentAssessment**(单笔评估)、**PaymentHistory**(有界窗口评估列表,默认 12 期)
- 信用分与及时性不是独立实体:是 Tenant 聚合根的派生事实,随聚合持久化

---

## 值对象(不可变,值相等,无身份)

- **TenantId**:强类型 ID,值相等。
- **Phone**:中国手机号格式校验;承载唯一键语义(INV-TN3)。
- **MaskedIdNumber**:脱敏身份证(如 `3401**********34`);构造只接受脱敏值,拒绝明文(INV-TN2)。
- **EmergencyContact**:{name, phone, relationship}。
- **TenantCategory**:{个人, 家庭}(D03 分类;枚举可经 settings 扩展)。
- **CreditScore**:1–5 星枚举值对象。
- **PaymentTimeliness**:[0,1] 两位小数值对象。
- **PaymentAssessment**:{dueDate, paidDate, daysLate, timely}。
- **PaymentHistory**:有界窗口(默认 12 期)评估列表;值相等;窗口裁剪规则入 settings。

## 领域服务(无状态,跨聚合协调,不持数据)

- **PaymentTimelinessCalculator**:纯函数 (PaymentHistory, windowMonths, minSamples) → PaymentTimeliness;规则唯一落 C2。
- **CreditScoringPolicy**:纯函数 (PaymentTimeliness, 分档阈值) → CreditScore;阈值取自系统设置,不硬编码在聚合内(同 C4 LateFeePolicy 先例)。
- **CreditRecalcService**:ingestPaymentConfirmed 编排——ACL 翻译 C4 事件 → Tenant.ingestPaymentConfirmed → 重算 → 「租客信用已更新」与聚合持久化同事务(R6);sourceEventId 幂等(R5)。

## 仓储契约(interface only,禁 ORM;返回领域对象,不暴露 SQL)

```java
interface TenantRepository {
    Optional<Tenant> findById(TenantId id);
    Optional<Tenant> findByPhone(Phone phone);   // INV-TN3 手机号唯一查重
    List<Tenant>     findActive();               // 运营列表(只读)
    void add(Tenant tenant);
    void remove(TenantId id);                     // 基础设施归档实现;领域层无删除命令(历史保留)
}
```

- 基础设施实现负责持久化/乐观锁;领域层零 ORM import(红线 R2)。
- 写操作幂等(R5):phone 唯一约束、sourceEventId 幂等表兜底,重复 add 为 no-op。

---

## 事件契约(发布方:C2)

### 「租客信用已更新」(TenantCreditUpdated)— A5 裁决发布方

发布时机:ingestPaymentConfirmed 同事务(与聚合持久化一起,R6);仅当 creditScore 或 paymentTimeliness 实际变化时发布(事件降噪)。

| 字段 | 类型 | 消费点 |
|---|---|---|
| eventId | string | 下游幂等键 |
| tenantId | TenantId | C3 签约风控(ACL TenantRef)、C8 统计投影 |
| creditScore | int(1–5) | C3 签约风控快照;C8 统计 |
| paymentTimeliness | decimal(0–1,两位) | C8 缴费及时性统计 |
| sourceEventId | string | C4「收款已确认」事件ID,幂等键(INV-TN6) |
| updatedAt | date | 审计 |

### 「租客档案已建档」(TenantProfileRegistered)

| 字段 | 类型 | 消费点 |
|---|---|---|
| eventId / tenantId / registeredAt | 标识与审计 | 下游幂等 |
| name / phone / maskedIdNumber / category | 档案快照 | C3 建档引用(载荷同样遵守脱敏纪律,INV-TN2) |

### 「租客档案已归档」(TenantProfileArchived)

- 载荷:tenantId、archivedAt、reason;消费:C8(历史保留统计);C3 终止归档联动后置。

## 供料契约(C2 消费方视角 → C4 事件扩展要求)⚠️

C4「收款已确认」(confirmPayment 同事务发布)必须扩展以下字段供 C2 计算缴费及时性:

| 字段 | 类型 | C2 用途 |
|---|---|---|
| paymentId / billId / tenancyId / tenantId | 标识 | 定位租客与账单 |
| amount | decimal | 核对(不进信用计算) |
| **paidDate** | date | 实收日——A5 供料核心 |
| **dueDate** | date | 账单应缴日(周期应缴日) |

注:C4 设计 G9 曾按"字段足够"悬置;本设计按 A5 裁决把 paidDate + dueDate 列为**硬供料契约**,随 C4 落地补齐(不改 c4 文档,缺口见 G-C2-1)。

## 防腐层(消费 C4;发布给 C3/C8;严禁直写上游表,R1)

| 方向 | 上游/下游 | 本地模型 | 翻译规则 |
|---|---|---|---|
| 消费 C4「收款已确认」 | PaymentAssessment | 只取 tenantId / dueDate / paidDate 三个事实;不消费账单与收款模型;金额不进信用计算 |
| 发布 C3 TenantRef | tenantId + creditScore 快照 | C3 只读信用分,档案细节不出 C2(c3 设计 ACL 表) |
| 发布 C8 统计投影 | tenantId + creditScore + paymentTimeliness | C8 只读投影,不入 C2 表(R1) |

---

## 五把尺子自检

| 尺子 | 结论 | 证据 |
|---|---|---|
| 1 单一真相源 | ✓ | 租客档案与信用/及时性事实唯一落 Tenant;实收真相在 C4——C2 只消费事件不代管;C3 经 ACL 只取快照;C8 只读投影;无跨上下文直写(R1) |
| 2 纵向闭环 | ✓ | 三个功能各自垂直切片:建档(Domain registerTenant + App + API + Test)、信用重算(Domain ingestPaymentConfirmed + App 事件订阅 + Test)、归档(Domain archiveTenant + App + Test);无横切 |
| 3 体量上限 | ✓ | Tenant:2 状态、4 命令 ≤ 8;无超限 |
| 4 可验证性 | ✓ | INV-TN1:空姓名/非法电话建档抛领域异常;INV-TN2:断言聚合与事件载荷无明文身份证、证件照不在领域模型;INV-TN3:同手机号二次建档抛重复异常;INV-TN4:creditScore=0/6、timeliness=1.5 被拒;INV-TN5:窗口 12 期内仅 2 笔(< minSamples=3)→ timeliness 保持旧值;INV-TN6:同一 sourceEventId 重放 → 聚合无变化、无重复事件;INV-TN7:Tenant 无租约清单 API,C3 ACL 只返回 tenantId+信用分;INV-TN8:archived 后 updateProfile 抛异常,收款事件到达 archived 档案不更新信用 |
| 5 不变量守卫 | ✓ | 全部业务规则在聚合根方法内(守卫抛领域异常);领域服务只编排不持规则;仓储 interface only、Domain 零 ORM import(R2);信用参数入 settings 不硬编码;写操作幂等(R5);状态变更与 Outbox 同事务(R6) |

---

## 设计文档缺口(供人类裁决)

| # | 缺口 | 影响 | 倾向 |
|---|---|---|---|
| G-C2-1 | C4「收款已确认」需补 paidDate + dueDate 供料字段 | 信用重算链路 | A5 已裁决发布方;字段补齐随 C4 G9 落地,本设计不改 c4 文档 |
| G-C2-2 | 观察窗口与最少样本数默认值 | timeliness 稳定性 | 12 期 / 3 笔入 settings,可调 |
| G-C2-3 | 信用分档阈值默认值 | 评分松紧 | 0.95 / 0.85 / 0.70 / 0.50 入 settings |
| G-C2-4 | 建档默认星级与重算触发时机 | 新租客评分 | 默认 3 星中性;样本达标或参数变更才重算 |
| G-C2-5 | 信用分下调是否触发人工复核/通知 | 风控闭环 | MVP 仅记录 + 发布事件;复核流后置 |
| G-C2-6 | 合租多租客(D03)下评分粒度 | 评分口径 | 按租客个体计(信用是人的属性);账单按租约分账归 C4 G10 |
| G-C2-7 | 身份证正反面照存储与验证流程 | D14 资产 | 加密资产引用;OCR/人工验证流程后置,聚合只持引用 |
| G-C2-8 | 租客历史跨上下文查询(C8 报表) | 统计口径 | C8 经事件投影,不回读 C2 表(R1) |

---

> 草稿:orchestrator 汇总后交人类裁决;确认后追加 docs/DECISIONS.md。
