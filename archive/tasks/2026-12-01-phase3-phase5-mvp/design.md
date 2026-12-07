# 设计

## 数据层

新增表：

- Thoughts：灵感、观点、观察、疑问。
- Topics：学习、研究、创作和项目主题。
- Evidence：研究证据和来源。
- Drafts：稿件、大纲和云文档。
- Knowledge Links：实体关系与置信度。
- Reviews：周报、月报和专题复盘。

扩展现有表：

- Inbox：Thought ID。
- Sources：Topic/Note/Question IDs。
- Notes：Topic IDs、Source ID、Status、Review 字段。
- Questions：Topic/Evidence IDs、研究结论。

## 关系设计

业务表保留可读 ID 文本，Knowledge Links 表保存 From/Relation/To。这样可以兼顾飞书查看、模型上下文和后续图谱扩展。

知识关联支持：

- Source / Note / Thought / Question / Evidence / Draft -> Topic。
- Evidence -> Question。
- Topic -> Topic related_to。

## 服务层

- KnowledgeService：Thought、Topic、关联、主题 bundle。
- KnowledgeIndex：SQLite FTS5 可重建全文索引。
- ResearchExecutor：研究计划、外部资料、Evidence、报告和回写。
- CreationExecutor：主题上下文、大纲、初稿、云文档和 Draft。
- ReviewService/Executor：周报、月报、缺口、主题建议、主题关系、观点演变、学习路径和间隔复习。
- Web Research：手工 URL、Tavily、Brave 和 HTML 正文抽取。

## Agent 调度

HybridExecutor 扩展：

- 视频处理 -> VideoPipeline。
- 研究 -> ResearchExecutor。
- 创作 -> CreationExecutor。
- 复盘 command -> ReviewExecutor。
- 其他 -> SimulationExecutor。

## 机器人路由

- `研究：...` -> Research Job。
- `创作：...` -> Creation Job。
- `周报`、`月报`、`知识缺口`、`主题建议`、`主题关系`、`观点演变`、`学习路径` -> Review Job。
- 普通文字 -> Inbox + Thought + OpenCode Go 整理。
- 视频 URL -> Inbox + 视频 Job。

## 幂等与恢复

- Bot 以 message_id 去重。
- Evidence 以 Topic ID + 原始来源去重。
- Knowledge Links 以 From/Relation/To 去重。
- Agent Job 使用 Claim Token、心跳、租约和 Checkpoint。
- 飞书不是事务数据库，跨表部分成功仍需后续补偿任务。

## 已知取舍

- 当前优先功能闭环，未做原生 linked-record 和复杂交互。
- Research/Creation 自动连续执行，不支持中途人工调整大纲。
- 关键词检索优先，语义 RAG 留作增强。
