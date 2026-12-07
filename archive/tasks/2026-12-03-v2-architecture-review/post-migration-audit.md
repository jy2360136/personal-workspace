# Personal AI OS V2-00 只读审计

- 审计时间：2026-12-03（Asia/Shanghai）
- 审计模式：只读；未修改 Base、表、字段、记录、视图或 Dashboard
- 只读校验：审计前后 17 张表的 revision 与记录数一致
- Base Token：`ZyxhbEhssarM15soWPXcUyAFnBh`
- 表数量：17
- 异常总数：57

## 表与记录

| 表 | 记录数 |
|---|---:|
| Agent Devices | 4 |
| Agent Jobs | 18 |
| Drafts | 1 |
| Evidence | 2 |
| Inbox | 10 |
| Knowledge Links | 40 |
| Notes | 53 |
| Questions | 50 |
| Reviews | 7 |
| Sources | 8 |
| Thoughts | 2 |
| Topics | 10 |
| 主题工作台 | 10 |
| 主题深入 | 26 |
| 关键词词云 | 89 |
| 创作发布 | 1 |
| 收集箱 | 9 |

## 已验证的结构问题

- `Topics` 当前缺少的治理字段：`Aliases`、`Canonical Topic`。
- 当前 Base 没有 `Topic Proposals`、`Topic Aliases`、`Topic Operations`、`Actions` 表。
- Topic 与 Note/Question/Source/Thought/Evidence/Draft 的关系目前主要由文本 ID 字段和 `Knowledge Links` 双写维护。

## Topic 审计

- Topic 总数：10
- 空主题：1
- 名称与 Note 标题相同的主题：0
- 只有一个 Note 且名称等于 Note 标题的主题：0
- 已有父主题的子主题：6
- 仍待处理的单 Note 标题主题：0
- 存在双向回填不一致的主题：0

按实际 Note 数排序：

| Topic | 类型 | 状态 | Note | Question | Source | 迁移建议 |
|---|---|---|---:|---:|---:|---|
| IP厚度与社区生态 | 学习主题 | 探索中 | 1 | 1 | 0 | KEEP_AS_CHILD_TOPIC |
| 多端互通与形态外溢 | 学习主题 | 探索中 | 1 | 1 | 0 | KEEP_AS_CHILD_TOPIC |
| 存量竞争 | 学习主题 | 探索中 | 1 | 2 | 0 | KEEP_AS_CHILD_TOPIC |
| 工业化内容生产 | 学习主题 | 探索中 | 1 | 2 | 0 | KEEP_AS_CHILD_TOPIC |
| 第三方流水口径 | 学习主题 | 探索中 | 1 | 1 | 0 | KEEP_AS_CHILD_TOPIC |
| 长生命周期产品 | 学习主题 | 探索中 | 1 | 1 | 0 | KEEP_AS_CHILD_TOPIC |
| AI 时代的人类价值与抗替代行业 | 研究主题 | 探索中 | 0 | 1 | 0 | KEEP_EARLY_STAGE_TOPIC |
| OAuth 2.0 与 OpenID Connect 分别解决授权和身份认证中的什么问题？ | 研究主题 | 创作中 | 0 | 0 | 0 | KEEP_RESEARCH_OR_CREATION_TOPIC |
| 二次元游戏厂商竞争与长线运营 | 学习主题 | 探索中 | 0 | 6 | 1 | KEEP_AS_PARENT_TOPIC |
| 智能组织能力 | 学习主题 | 探索中 | 0 | 0 | 0 | ARCHIVE_REVIEW |

## Note / Question 审计

- Note 总数：53
- 无 Source 的 Note：0
- 无 Topic 的 Note：47
- 多 Topic Note：0
- 同内容重复 Note 组：0
- Question 总数：50
- 无 Topic 的 Question：35
- 来源类型要求 Source 但 Source 为空的 Question：0
- 重复问题文本组：0

## Knowledge Links

- Link 总数：40
- 业务表中有 Topic 关联、但 Knowledge Links 缺关系的组合：0
- 重复关系：0
- 悬空或非法引用：0

## 工作台投影重复

- `主题深入` 投影行数：26
- 同一对象跨多个主题重复展示：0 个对象

## 异常数量

| 严重度 | 数量 |
|---|---:|
| P0 | 4 |
| P1 | 53 |
| P2 | 0 |

## 异常类型

| Code | 数量 |
|---|---:|
| QUESTION_MISSING_TOPIC | 35 |
| QUESTION_MISSING_SOURCE_TYPE | 15 |
| SCHEMA_MISSING_TABLE | 4 |
| SCHEMA_MISSING_TOPIC_FIELD | 2 |
| EMPTY_TOPIC | 1 |

## 当前迁移状态

- 已有 6 个子主题带 `Parent Topic ID`。
- 仍待处理的单 Note 标题主题：0。
- 主题深入投影已按最具体主题归属展示，并对父子重复做防御性去重。
- 后续仍需补 Topic Aliases、Canonical Topic、Topic Proposal、Topic Operations 和 Actions。

## 输出文件

- `topic-audit.csv`
- `note-audit.csv`
- `question-audit.csv`
- `knowledge-link-audit.csv`
- `anomalies.csv`
- `topic-migration-candidates.csv`
- `topic-migration-map.csv`
- `workbench-duplicate-rows.csv`
- `base-schema.json`
- `raw/`：17 张表的完整原始记录、字段和视图。
