# Backlog 骨架 — Epic 提取(Step 1/3)

- **状态**:已确认(2026-12-06;Epic 清单通过,Step 2 从 C4 开始拆 Story)
- **阶段**:阶段3→4 衔接 · planner 角色 · Map-Reduce 纪律 Step 1
- **本轮边界**:只输出全量 Epic 清单 + 上下文映射关系;Feature 仅列**已批准战术设计**(C4/C5)可直推出的粗粒度业务闭环候选,Story 层留待 Step 2,严禁一次全量展开
- **依据载荷(白名单)**:docs/ddd/strategy/context-map.md(已批准)、docs/ddd/tactical/c4-billing-payment.md(已批准)、docs/ddd/tactical/c5-metering-billing.md(已批准)、docs/index-cards/RENTAL_MVP_REQUIREMENTS.md(D03)

## 0. 映射法则(本轮预设)

| 层级 | 法则 |
|---|---|
| Epic | ≡ 限界上下文;Epic ID 直接沿用上下文 ID(C1–C9),追溯链最短 |
| Feature | = 聚合生命周期/核心业务流闭环;禁 CRUD 式拆分(如"创建接口"),必须业务价值闭环 |
| Story | = 用户场景/验收标准(作为…我希望…以便…);仅当 Feature 过复杂时拆解,Step 2 执行 |
| 追溯性 | 每个 Epic/Feature 标注设计文档来源(如 c4-billing-payment.md#RentBill) |

## 1. 全量 Epic 清单(9 Epic)

| Epic ID | Epic 名称(限界上下文) | Feature ID | Feature 名称(业务闭环) | 核心领域事件/聚合 | 涉及上下文映射 | 来源依据 |
|---|---|---|---|---|---|---|
| C1 | 房源与招租 | — | 待设计占位 | 候选聚合:House/Room、招租线索(战术设计未批准) | C1↔C3 Partnership(候选);C6→C1 Customer/Supplier | context-map.md#C1;D03 房屋管理 |
| C2 | 租客 | — | 待设计占位 | 候选聚合:Tenant(A5 信用更新发布方悬置) | C2→C3 Customer/Supplier | context-map.md#C2;D03 租客管理 |
| C3 | 租赁合同 | — | 待设计占位 ⚠️ C4 上游依赖 | 候选聚合:Contract/Tenancy、Deposit | C3→C4 Customer/Supplier(ACL 表1) | context-map.md#C3 |
| C4 | 账单与收款 | F-C4-1 | 账单生成与分项并入闭环 | 事件:账单已生成/水电已并入账单/公共分摊已并入账单/账单缺口已识别;聚合:RentBill(BillLine 实体) | C3→C4、C5→C4、C9→C4(均经 ACL) | c4-billing-payment.md#RentBill |
| C4 | 账单与收款 | F-C4-2 | 收款确认闭环 | 事件:收款已登记/收款已确认/账单已结清;聚合:PaymentRecord + RentBill.applyPayment 同事务(R6) | C4→C8 入账事件;C7 消费提醒 | c4-billing-payment.md#PaymentRecord |
| C4 | 账单与收款 | F-C4-3 | 逾期与滞纳金闭环 | 事件:租金已逾期/滞纳金已产生;聚合:RentBill(markOverdue/applyLateFee;G1 已裁决按月计·全额基数) | C4→C7(1/3/7 天梯度);C4→C8 | c4-billing-payment.md#RentBill |
| C4 | 账单与收款 | F-C4-4 | 账单减免闭环 | 事件:账单已减免;聚合:RentBill(waiveBill,原因必填,G5) | —(单操作人,审批流后置) | c4-billing-payment.md#RentBill |
| C5 | 抄表与计费 | F-C5-1 | 抄表读数确认闭环 | 事件:读数已离线采集/同步批次已提交/读数已录入/OCR已跳过/读数已确认;聚合:MeterReading + Meter(水位同事务推进) | C5→现有电费系统 Conformist/ACL;C5→C4 事件契约 | c5-metering-billing.md#MeterReading |
| C5 | 抄表与计费 | F-C5-2 | 用量计算与出账闭环 | 事件:用量已计算/估算数据已生成;聚合:Usage + Meter(换表分段 INV-M4) | C5→C4(「用量已计算」契约,eventId=幂等键) | c5-metering-billing.md#Usage |
| C5 | 抄表与计费 | F-C5-3 | 供电局核销闭环 | 事件:供电局度数已录入/核销已确认/对账异常已告警;聚合:PowerCompanyDaily(只告警不动钱 INV-E3) | C5→外部供电局 ACL;A6:核销≠财务对账 | c5-metering-billing.md#PowerCompanyDaily |
| C5 | 抄表与计费 | F-C5-4 | 表计建档与换表闭环 | 事件:表计已建档/表计类型已配置/电表已更换;聚合:Meter + MeterReplacement | C5 引用 rooms 不复制(红线 R1) | c5-metering-billing.md#Meter |
| C6 | 维修 | — | 待设计占位(MVP 维修简化版) | 候选聚合:Repair | C6→C1 Customer/Supplier | context-map.md#C6;D03 维修简化版 |
| C7 | 通知 | — | 待设计占位(MVP 提醒节奏) | 候选聚合:Reminder(纯下游消费者) | 全部业务上下文→C7 Customer/Supplier | context-map.md#C7;D03 提醒节奏 |
| C8 | 财务对账与统计 | — | 待设计占位(MVP 收支统计) | 候选聚合:Transaction 流水、报表投影 | C4+C5+C6+C9→C8 只读投影(严禁直写 R1) | context-map.md#C8;D03 收支统计 |
| C9 | 公共支出 | — | 待设计占位(A3 已裁决独立成上下文) | 候选聚合:PublicExpense | C9→C4 Customer/Supplier(分摊并入账单) | context-map.md#C9 |

> 待设计 7 个上下文(C1/C2/C3/C6/C7/C8/C9)的 Feature/Story 在其战术设计批准后按同法则提取;C3 为 C4 F-C4-1 的上游依赖,建议紧随 C4 之后设计。

## 2. 上下文映射关系(承接 context-map.md §3,已批准)

| 关系 | 类型 | 保护方式/理由 |
|---|---|---|
| C3 租赁合同 → C4 账单与收款 | Customer/Supplier | C4 用 ACL 把租约条款翻译为账单参数,上游改条款不击穿账单逻辑 |
| C2 租客 → C3 租赁合同 | Customer/Supplier | C3 只取租客标识+信用分,防腐 |
| C1 房源与招租 ↔ C3 租赁合同 | Partnership(候选) | 签约→已租、退租→空闲双向事件依赖;若判弱耦合降为 Customer/Supplier |
| C5 抄表与计费 → C4 账单与收款 | Customer/Supplier | C4 消费「用量已计算」;读数模型≠账单模型,严禁直写上游表(红线 R1) |
| C5 → 现有电费系统(外部) | Conformist / ACL | rooms/power_company_daily 为上游,本上下文防腐消费 |
| 全部业务上下文 → C7 通知 | Customer/Supplier | 通知纯下游,零反向依赖;事件丢失只影响提醒不影响业务 |
| C4+C5+C6+C9 → C8 财务对账 | Customer/Supplier | C8 消费入账事件构建只读投影,严禁直写各上下文表(R1) |
| C6 维修 → C1 房源 | Customer/Supplier | C6 发「维修工单已报修」,C1 决定状态变更,不感知工单细节 |
| C9 公共支出 → C4 账单 | Customer/Supplier | 分摊金额并入账单(D16 方案) |
| C1~C9 彼此(无直接数据依赖) | Separate Ways | 各上下文独立演进,仅经事件协作 |
| 候选 Shared Kernel(小) | Shared Kernel(候选) | 账单状态枚举(pending/partial/paid/waived)+ 金额 Decimal 约定共享;优先事件传递,共享内核只留枚举与 R4 |
| 外部支付/短信/地图服务 | ACL | 微信支付、模板消息、短信等第三方一律防腐,不入业务模型 |

## 3. MVP 范围对齐(D03 → Epic)

| D03 MVP 模块 | 对应 Epic | 战术设计状态 |
|---|---|---|
| 房屋管理 | C1 | 待设计 |
| 租客管理 | C2 | 待设计 |
| 合同管理 | C3 | 待设计(⚠️ C4 上游依赖) |
| 租金管理 | C4 | **已批准** ✓ |
| 收支统计 | C8 | 待设计 |
| 维修简化版 | C6 | 待设计 |
| 与电费系统集成 | C5 | **已批准** ✓ |
| 提醒节奏(付款前3天/逾期1/3/7天) | C7 | 待设计 |
| 公共支出 | C9 | MVP 外(D16 增量;A3 已裁决独立) |

## 4. 待人类确认(本轮停点)

1. **Epic 清单**:9 Epic 一一对应 9 限界上下文,是否确认?
2. **Feature 粒度**:C4/C5 各 4 个粗粒度业务闭环候选是否合适(过粗/过细请裁决)?
3. **建议首个确认 Epic:C4 账单与收款**——理由:已批准设计最厚(2 聚合根、14 条不变量、13 个命令、3 张 ACL 表、G1/G2/G3/G7 已裁决),且是 MVP 核心收入闭环(账单生成与收款确认);其 F-C4-1 的 ACL 模式是 C5 事件契约的对齐基准,C4 确认后可立即进入 Story 拆解。
4. **悬置项**:A2(C1 是否独立)/A4(房屋状态态数)/A5(信用更新发布方)/A6(核销 vs 对账术语)随各上下文战术设计一并解决,不阻塞 Epic 清单确认。
