# Phase 3～5 一次性 MVP

## 状态

- 状态：核心 MVP 已完成，等待用户验收 UI/UX。
- 完成日期：2026-12-01。
- 自动化测试：55 项通过。
- 真实链路：Research、Creation、Weekly、Monthly、Knowledge Gaps、Topic Suggestions 已完成；Topic Relations、Viewpoint Evolution、Learning Path 已真实完成并生成云文档。

## 需求

在不等待个性化 UI/UX 的前提下，完成第一版 PRD 的 Phase 3、Phase 4、Phase 5 核心功能：

- Thoughts、Topics、Evidence、Drafts、Knowledge Links、Reviews 数据模型。
- 知识关联、Thought 转 Topic、Question/Source/Note 关联 Topic。
- 飞书工作台核心视图。
- Research Job、研究计划、外部资料、Evidence、研究报告。
- Drafts、大纲、初稿、云文档和溯源。
- 周报/月报、知识缺口、主题建议、主题关系、观点演变、学习路径、复习和检索。
- 机器人研究、创作和复盘指令。
- 换电脑后可重复执行的数据表和视图初始化脚本。

## 非目标

- 本轮不根据个性化 UI/UX 意见调整字段顺序、视图布局和仪表盘。
- 当前不做语义向量检索/RAG 和知识图谱可视化。
- 当前不做大纲人工确认后暂停继续生成。
- 不把 OpenCode Go Key 写入飞书或仓库。

## 验收标准

- [x] 新表、关联字段、核心视图可实际使用。
- [x] 文本灵感进入 Thoughts，并可转 Topic。
- [x] Source/Note/Question/Evidence/Draft 可关联 Topic。
- [x] 研究任务生成 Evidence 和报告云文档。
- [x] 创作任务生成大纲、初稿云文档和 Draft 记录。
- [x] 周报/月报、知识缺口、主题建议生成云文档。
- [x] 主题关系、观点演变、学习路径代码与任务路由完成。
- [x] 知识索引可搜索真实内容。
- [x] 云机器人部署且不影响 jy_chan。
- [x] 自动化测试和工作区卫生检查通过。

## 关键证据

- 研究：`phase-58adb811c466` -> https://my.feishu.cn/docx/C3YudZLP7oBxnlxXhWgckNIQnEf
- 创作：`phase-f20e7d1f079e` -> https://my.feishu.cn/docx/RaTOdounio3yfaxS8necwQ8ynse
- 周报：`phase-122e80e1fa55` -> https://my.feishu.cn/docx/WDxNdEPq0osuWrxZjVYcu42enTb
- 月报：`phase-629d225669c1` -> https://my.feishu.cn/docx/MUsddAZBLohiTBxxoW0cDPvhnzd
- 知识缺口：`phase-416987beb3e8` -> https://my.feishu.cn/docx/HbApddgb3oWoxJx51Hgc6qXNnkc
- 主题建议：`phase-9838eb1b9ca2` -> https://my.feishu.cn/docx/D2OGdCoVaoSnwGx4BDYcXuK6neg

## 遗留

- 飞书 native linked-record 和关系自动同步。
- 研究与创作的人工确认、版本对比。
- UI/UX 与仪表盘按用户反馈调整。
- 语义检索/RAG、知识图谱可视化。
- 并发领取压力测试和 Windows 开机自启。


