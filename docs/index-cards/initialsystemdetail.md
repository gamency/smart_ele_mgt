# L1 卡:现有电费系统功能详情(含部署环境问答)
- L0 ID: D19
- 原文:Doc/initialsystemdetail.md(99 行)

## 章节结构
- 📊 系统概述
- 🚀 快速开始
- 📁 项目结构
- 🗄️ 数据库表结构
- 🔧 主要功能
- 📊 对账逻辑

## 关键内容
- 系统定位:Flask 智能电费管理系统,面向多户出租房,支持电表抄表、费用计算、供电局对账、统计分析;环境 Python 3.9+、SQLite 3.35+
- 结构:app.py 入口、models.py(7表)、routes/(main 主页+对账、room、entry、admin)、utils/(calc 计算核心、estimation 估算、export Excel导出)、templates 16个
- 七表:rooms(楼层/名称/电价/状态)、meter_points(7个固定抄表时间 00/10/12/15/18/21/24点)、meter_readings(读数+审计)、daily_stats(日统计用电量费用)、power_company_daily(供电局每日度数)、meter_changes(电表更换)、change_logs(变更审计)
- 功能四块:基础管理(房间CRUD、7点抄表录入、电表更换、楼层统计)、计算分析(精确计算、缺失估算、跨期统计、Excel导出)、对账系统(供电局度数录入、自动对比、漏抄/偷电检测、图表)、系统管理(批量、备份、审计、CLI)
- 对账逻辑:供电局APP取整栋总度数→录入 power_company_daily→系统算各户总和→对比;正常=系统≥供电局(公共用电)、异常=系统<供电局(漏抄)、未录入=等待
- 部署环境(文末问答):Linux 笔记本 + Android 手机 + Chrome/微信浏览器;局域网 IP 不固定(一天一变到半年不变),需设计同步地址配置方式
- OCR 选型:腾讯云 GeneralAccurateOCR(通用印刷体识别)
- 现存痛点:26个电表×7时间点=每天182张图、182次人工读数录入,拍照模糊还要重拍;试过 OCR/大模型,清晰度差时识别不出、token 成本高;算费不准会被租客认为坑人;离线/不同网段是常态
- 期望:不追求 AI 全自动一步到位,但痛点要最大缓解;准确性必须保证、数据不齐要有兜底机制,系统为省事而非增负

## 领域线索(供事件风暴用)
- 业务术语:抄表点位、供电局对账、漏抄/偷电、电表更换、估算兜底、局域网部署
- 聚合候选:Room、MeterPoint、MeterReading、DailyStat、PowerCompanyDaily、MeterChange、ChangeLog
- 上下文候选:抄表录入上下文、对账上下文(外部供电局数据)、估算上下文
- 关键约束:离线可用、准确性优先、人工录入减负(OCR 半自动)
- 事件候选:读数录入、供电局度数录入、对账异常告警

## 关联文档
- PROJECT_ANALYSIS.md — 同一系统的表结构与功能清单,互为补充
- DEVELOPMENT_GUIDE.md — 同一系统的开发/运维操作手册
- DEVELOPMENT_CHECKLIST.md — 其 MVP 集成清单中"与电费系统数据关联"依赖本文档描述的现有功能
