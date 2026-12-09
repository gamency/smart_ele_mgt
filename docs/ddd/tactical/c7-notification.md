# Tactical Design: C7 通知上下文(Notification)

- **状态**: 草稿
- **关联战略设计**: docs/ddd/strategy/context-map.md#C7
  - owns: 提醒规则预置(付款前3天/合同提前30天/逾期第1/3/7天)、多渠道投递(系统/微信/短信/邮件)、已读/已处理状态
  - 不owns: 任何业务触发条件(规则参数归 owning 上下文,通知只消费事件)
- **依据载荷(白名单)**: D14(reminders 多态表设计:target_type+target_id、待发送→已读→已处理、四渠道)、C4 已批准设计(逾期事实=应缴日+1、标红=逾期≥7 天——G7 裁决后 1/3/7 提醒梯度归 C7 消费)、C3 已批准设计(合同到期/退租事件——通知触发源)
- **定位**: 纯下游消费者,零反向依赖(context-map §3:全部业务上下文 → C7 为 Customer/Supplier,通知为纯下游);事件丢失只影响提醒不影响业务
- **克制原则**: C7 是最薄的上下文——不持业务真相、不算业务触发条件、不回写上游;只做三件事:消费事件、投递、追踪
- **聚合内部结构图**: ![C7 聚合 ERD](c7-notification.erd.html)(同目录)

---

## 聚合

### Reminder(提醒)— 聚合根

一句话:一条提醒 = 对某业务事实的一次投递义务(何时触发、通过什么渠道、送达谁、读到哪一步);业务真相全部在上游,C7 只持有引用与投递状态。

**不变量**

| # | 不变量 |
|---|---|
| INV-R1 | 目标引用必填:targetType+targetId 必填,指向 owning 上下文的事实(账单/租约/实收/维修…);C7 不解析目标内容,只存引用(D14 多态表语义) |
| INV-R2 | 触发日期源自事件:triggerDate = 事件载荷日期 ± 预置规则模板偏移;C7 永不自行扫描上游业务表推算日期(零反向依赖的守卫) |
| INV-R3 | 模板与事实分离:规则模板与默认偏移(3/30/1/3/7)归 C7 预置(settings 可调);触发事实(应缴日/到期日/逾期日)归 owning 上下文,只经事件载荷流入 |
| INV-R4 | 状态机单向:待发送 → 已发送 → 已读 → 已处理;待发送可取消,已发送后不可取消、不可改 |
| INV-R5 | 已读前置已处理:markProcessed 仅接受已读状态提醒 |
| INV-R6 | 幂等三处:创建幂等(同一 sourceEventId+ruleId 只建一条,R5)、已读幂等(重复 markRead no-op)、已处理幂等(重复 markProcessed no-op) |
| INV-R7 | 不持业务真相:Reminder 不存金额/条款/用量等业务字段;展示文本仅事件载荷的只读快照(NotificationContent),随事件冻结 |

**命令 → 事件(过去时业务语言)**

| 命令 | 触发来源 | 产出事件 | 守卫 |
|---|---|---|---|
| createReminder(event, rule)[事件消费者内部] | 上游事件(C4/C3 经 ACL) | (不发领域事件,登记待发送) | INV-R1/R2/R3/R6;按 sourceEventId+ruleId 幂等 |
| deliver(reminderId) | 投递调度(App 层:triggerDate ≤ 今日的待发送队列) | 提醒已发送 | INV-R4;状态变更与事件同事务(R6) |
| markRead(reminderId) | 接收方已读(系统渠道自动;微信/短信/邮件回执) | 提醒已读 | INV-R4/R6 |
| markProcessed(reminderId) | 接收方确认处理(人工标记) | 提醒已处理 | INV-R5/R6 |
| cancelReminder(reminderId, reason)[内部管理,无事件] | 上游事实作废(如账单减免后取消未发送提醒) | (不发领域事件,仅状态置已取消) | INV-R4;仅待发送可取消 |

状态机:`待发送 →(投递)→ 已发送 →(已读)→ 已读 →(处理)→ 已处理`;`待发送 →(取消)→ 已取消`(终态)。

**关联值对象**(定义见 §值对象)

- ReminderTarget(多态目标引用)、DeliveryChannel(渠道)、ReminderKind(规则模板标识)、NotificationContent(展示快照)、TriggerDate(触发日期)。

---

## 值对象(不可变,值相等,无身份)

- **ReminderTarget**:{targetType ∈ {bill, tenancy, payment, repair, other}, targetId};多态引用(D14 target_type+target_id),值相等;C7 不解释 targetId 语义。
- **DeliveryChannel**:{system, wechat, sms, email};枚举值对象,携带展示名;渠道参数(模板消息ID/短信签名等)属基础设施注记,不入业务模型。
- **ReminderKind**:{paymentBefore, leaseExpiry, overdueDay};预置规则模板标识,值相等。
- **NotificationContent**:{title, body, displaySnapshot};事件载荷的只读展示快照,冻结不可变(INV-R7);投递时无需回查上游。
- **TriggerDate**:LocalDate 包装;值相等。

---

## 领域服务(无状态,跨聚合协调,不持数据)

- **ReminderEnqueuer**(事件消费编排):订阅上游事件 → 按预置规则模板匹配 → 调 Reminder.createReminder;纯模板匹配,不持业务规则(规则参数在 settings、触发事实在事件载荷);零上游表扫描。
- **ReminderDispatcher**(投递调度):每日 findPendingAsOf → deliver;渠道失败重试/降级属基础设施,不在领域。
- **ChannelPreferenceResolver**(渠道解析):纯函数(接收方联系方式快照, ReminderKind) → 渠道序列;联系方式来自 C2 ACL 只读快照,缺失渠道以系统渠道兜底(系统渠道必达)。

---

## 仓储契约(interface only,禁 ORM;返回领域对象,不暴露 SQL)

```java
interface ReminderRepository {
    Optional<Reminder> findById(ReminderId id);
    List<Reminder> findPendingAsOf(LocalDate date);       // 投递调度扫描(INV-R2)
    List<Reminder> findByTarget(ReminderTarget target);   // 目标对象的历史提醒
    List<Reminder> findUnreadByTarget(ReminderTarget t);  // 未读追踪/催办
    void add(Reminder reminder);
    void remove(ReminderId id);
}
```

- 基础设施实现负责持久化/乐观锁;领域层零 ORM import(红线 R2)。
- 写操作幂等(R5):add 以 (sourceEventId, ruleId) 唯一约束兜底,重复消费同一上游事件 no-op。

---

## 防腐层(消费 C3/C4/C2;零反向依赖,严禁直写上游表,R1)

**表 1 — C4 账单事件 → 提醒(付款/逾期梯度)**

| 上游(C4) | 本地(Reminder) | 翻译规则 |
|---|---|---|
| 「账单已生成」{billId, tenancyId, dueDate} | paymentBefore 提醒 ×1 | triggerDate = dueDate − 3(模板偏移);target = bill |
| 「租金已逾期」{billId, overdueSince=应缴日+1} | overdueDay 提醒 ×3 | triggerDate = overdueSince + {0, 2, 6},对应逾期第 1/3/7 天(G7 裁决梯度);target = bill |
| 「账单已减免」「收款已作废」 | cancelReminder | 仅待发送可取消;已发送提醒不动 |

**表 2 — C3 租约事件 → 提醒(到期梯度)**

| 上游(C3) | 本地(Reminder) | 翻译规则 |
|---|---|---|
| 「租约即将到期」{tenancyId, endDate}(C3 ExpiryScanner 于 T-30/T-7 发布) | leaseExpiry 提醒 | triggerDate = 事件到达日;提前量由 C3 调度保证(提醒参数归 C3,投递归 C7);target = tenancy |
| 「合同已到期」「合同已终止」 | 不再新建到期提醒 | 已建提醒自然走完生命周期 |

**表 3 — C2 租客联系方式 → 投递参数**

| 上游(C2) | 本地 | 翻译规则 |
|---|---|---|
| 租客档案(手机号/微信/邮箱,只读快照) | DeliveryRecipient | 仅取联系方式与渠道偏好,不取信用/档案细节;缺失渠道以系统渠道兜底 |

> 事件丢失只影响提醒不影响业务(context-map §3);C7 不回写任何上游——「提醒已处理」不回执上游,processed 为本地终态事实(零反向依赖)。

---

## 五把尺子自检

| 尺子 | 结论 | 证据 |
|---|---|---|
| 1 单一真相源 | ✓ | 提醒事实唯一落 Reminder;应缴日/到期日/逾期日真相在 C4/C3,仅经事件载荷流入 triggerDate 计算与展示快照;C7 无上游表引用、无反向写(R1) |
| 2 纵向闭环 | ✓ | 三个功能各自垂直切片:提醒登记(Domain createReminder + App 事件处理器 + Test)、投递(Domain deliver + App Dispatcher + Test)、已读/已处理追踪(Domain + API + Test);无横切 |
| 3 体量上限 | ✓ | Reminder:5 状态(待发送/已发送/已读/已处理/已取消)、5 命令 ≤ 8/12;单聚合,无需再拆——薄上下文不膨胀 |
| 4 可验证性 | ✓ | INV-R1:空 target 拒绝;INV-R2:注入「账单已生成」事件断言 triggerDate=dueDate−3;INV-R4:已发送再 deliver no-op、已发送不可取消;INV-R5:未读 markProcessed 拒绝;INV-R6:重复 sourceEventId 只建一条、重复 markRead/markProcessed no-op;INV-R7:NotificationContent 冻结 |
| 5 不变量守卫 | ✓ | 全部规则在聚合根方法内(守卫抛领域异常);领域服务只编排不持规则;仓储 interface only、Domain 零 ORM import(R2);写操作幂等(R5);投递状态变更与「提醒已发送」同事务(R6) |

---

## 设计文档缺口(供人类裁决)

| # | 缺口 | 影响 | 倾向 |
|---|---|---|---|
| G-C7-1 | C3 需增补 T-30/T-7「租约即将到期」事件(现 ExpiryScanner 仅 end_date 到达发「合同已到期」) | leaseExpiry 提醒的前置事件;C7 不能自扫上游表(零反向依赖) | 请 C3 扩 ExpiryScanner 发两事件(与 C3 设计注记"到期前 30/7 天事实供 C7 提醒"对齐);或首版仅付款/逾期提醒 |
| G-C7-2 | 逾期梯度 3 条独立提醒 vs 1 条多梯度提醒 | 已读/已处理追踪粒度 | 3 条独立(每条可独立追踪,贴合 D14 状态机) |
| G-C7-3 | 接收方联系方式来源:C2 ACL 只读快照 vs 上游事件载荷携带 | 投递参数获取路径 | C2 ACL 只读快照(解耦,事件载荷不塞联系方式) |
| G-C7-4 | 渠道失败重试/降级(系统→短信 fallback) | 投递可靠性 | 基础设施层,不在领域;首版系统渠道必达 |
| G-C7-5 | 维修/其他提醒模板(D14 reminders 多态表支持 repairs target) | 规则模板扩展 | 后置:新增模板即可,聚合不变 |
| G-C7-6 | 「提醒已处理」是否回执上游 | 反向依赖风险 | 不回执(零反向依赖);processed 为本地终态事实 |

---

> 草稿:orchestrator 汇总后交人类裁决;确认后追加 docs/DECISIONS.md。
