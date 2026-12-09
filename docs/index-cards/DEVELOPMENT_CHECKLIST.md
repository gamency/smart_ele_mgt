# L1 卡:智能房屋出租管理系统 - 开发启动检查清单
- L0 ID: D17
- 原文:Doc/DEVELOPMENT_CHECKLIST.md(624 行)

## 章节结构
- ✅ 前期准备完成情况
- 🎯 开发前验证清单
- 🚀 MVP开发启动清单
- 🤖 AI功能开发清单
- 📁 代码结构清单
- 🔧 技术配置清单
- 🧪 测试清单
- 📋 部署清单
- 📊 监控指标清单
- 🔄 迭代计划清单
- 🎯 成功标准检查清单
- 📞 应急响应清单

## 关键内容
- 前置文档全部勾选完成(需求3篇 + 架构6篇 + 总览1篇),结论"开发前准备完成,可立即启动开发"
- 开发前验证待办:3-5个小县城房东深度访谈(痛点/付费意愿/AI接受度)、Flask+SQLite扩展性、Web Speech API 与图片识别可行性、竞品与市场空白点调研
- MVP 4周计划:周1基础框架(rental_bp 蓝图、House/Tenant/Contract/Transaction/Repair 模型、rooms 扩展 house_id/contract_id/tenant_id);周2房屋/租客/合同管理;周3租金账单/收款/逾期提醒、维修工单、统计分析;周4与电费系统集成、统一看板、权限、备份
- AI 三阶段:阶段1基础AI(语音交互、规则引擎意图识别、微信集成);阶段2智能助手(租金/合同/维修提醒、收入与租客行为分析、身份证/收据图片识别);阶段3高级AI(租金/信用评分/空置率预测、定价与匹配推荐、自动催收/续约)
- 代码结构:rental/(models/routes/forms/utils)、ai/(nlp_engine、voice_processor、image_recognizer、ml_models)、static、migrations/
- 新增依赖 pandas、scikit-learn、pytesseract、opencv;配置含 OCR_PROVIDER=baidu、AI_ENABLED、WECHAT/SMS/EMAIL 通知开关
- 测试四层:功能(房屋/租客/合同/租金/维修 CRUD)、集成(入住/收租/维修/退租全流程、电费-租金关联)、性能(100房屋/500租客/1000交易、10并发、页面<2s)、体验(中老年用户、手机端)
- 监控指标:系统可用性>99.5%、错误率<0.1%;财务 CAC<50元、LTV>500元、利润率>70%
- 成功标准:10个真实房东持续使用30天、满意度>4.0、付费转化率>10%、月收入1万元;季度节奏 Q1 MVP→Q2 增长→Q3 AI→Q4 商业化;应急响应15分钟内确认故障

## 领域线索(供事件风暴用)
- 业务术语:房屋出租、租客、合同、租金账单、逾期提醒、维修工单、空置率、电费对账
- 聚合候选:House、Tenant、Contract、Transaction(租金)、Repair、Reminder、Setting
- 上下文候选:出租管理上下文(rental/)、AI助手上下文(ai/)、与现有电费系统上下文的电费-租金数据关联
- 用户画像:小县城房东,中老年、手机端操作为主

## 关联文档
- RENTAL_MVP_REQUIREMENTS.md / RENTAL_MANAGEMENT_REQUIREMENTS.md / AI_ASSISTANT_REQUIREMENTS.md — 清单前置引用,需求来源
- ARCHITECTURE_*.md / DATABASE_DESIGN.md — 前置架构文档,清单按其扩展 rooms 表与模块结构
- PROJECT_ANALYSIS.md — 现有电费系统现状,是 MVP 第4周的集成对象
