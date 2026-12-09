# L1 卡:AI辅助功能 - 技术实现方案
- L0 ID: D09
- 原文:Doc/AI_TECHNICAL_IMPLEMENTATION.md(1398 行)

## 章节结构
- 技术架构总览(分层架构设计)
- 语音交互实现方案(语音识别 / 语音合成)
- NLP引擎实现(规则引擎+ML混合 / 上下文管理)
- 图片识别实现(身份证识别 / 本地轻量级识别)
- 机器学习模型实现(租金预测 / 租客信用评分)
- 与现有系统集成(路由扩展 / 应用初始化)
- 前端集成(AI助手界面组件)
- 部署方案 / 性能优化 / 安全考虑
- 快速开始指南(5步)

## 关键内容
- 在现有 Flask+SQLite 分层架构上叠加"AI服务层"(NLP引擎/ML模型/计算机视觉),表现层扩展为语音/文字/图片三通道交互。
- 语音识别三方案对比:浏览器原生 API(推荐,免费/隐私好/仅 Chrome-Edge)、腾讯云/阿里云 API(准/收费)、Vosk 本地模型(离线/资源占用大);TTS 用浏览器 speechSynthesis。
- NLP 采用规则引擎优先 + ML 备用混合:规则匹配置信度 >0.8 直接返回,否则走 ML;意图识别靠关键词规则(租金/房屋/租客/合同/维修/报表),实体提取靠正则(金额、房号、姓名、日期)。
- 对话上下文管理:context_stack 保留最近 10 轮,follow_up_map 定义后续意图链(add_house→set_rent/add_tenant/add_contract 等)。
- 图片识别:主选百度 OCR API(身份证正面解析姓名/证件号/性别/民族/出生/住址),备选本地 Tesseract+OpenCV(灰度化/Otsu二值化/中值去噪)。
- 租金预测:LinearRegression + StandardScaler,joblib 持久化,支持 update_model 在线增量训练,输出建议租金区间(±10%)。
- 租客信用评分:RandomForestClassifier,6 特征(缴费历史/合同完成率/损坏/投诉/推荐/收入稳定性)→ 1-5 级 + 押金建议。
- 集成方式:ai_bp 蓝图挂 /api/ai 前缀,process-voice/process-query 路由统一入口,execute_intent 分发到查租金/空房/加房/加租客/到期合同/报表。
- 性能:process_query lru_cache 缓存、ThreadPoolExecutor(4 workers)异步化、SGDClassifier 轻量在线学习。
- 安全:输入长度/敏感词校验、login_required 权限、身份证号/手机号脱敏;本地部署起步,模型存 ml_models/ 目录。

## 领域线索(供事件风暴用)
- 聚合候选:House(房源)、Tenant(租客)、Contract(合同)、Transaction(收支)、RentalPayment(租金收缴)
- 意图即命令:query_rent_amount / query_unpaid_rent / remind_rent / query_vacant_houses / add_house / add_tenant / query_expiring_contracts / add_repair / generate_report
- 上下文候选:ConversationContext(对话上下文栈)、RentPrediction(租金预测)、TenantCredit(信用评分)
- 业务术语:收租/欠租/空置房/合同到期/押金/信用等级/身份证 OCR

## 关联文档
- AI_ASSISTANT_REQUIREMENTS(D04):本文是其技术落地版,需求条目一一对应。
- AGENT_*系列(D05-D08):同属 AI 演进阶段,交互设计与实现互补。
- ARCHITECTURE_ANALYSIS(D10):AI 层直接复用其 Flask 蓝图+分层架构底座。
