# 飞书学习看板参考与设计约束

- 调研日期：2026-12-02
- 目的：用成熟模板约束设计，不自由发挥样式。

## 官方模板参考

### 1. 简洁版-个人任务看板

- 链接：https://www.feishu.cn/base/HIJYbv7HNaOdGHsIVbschIOFnSd
- 开发者：飞书科技
- 结构：
  - 个人任务仪表盘
  - 个人任务看板
  - 模板使用说明
- 看板列：未开始、进行中、已完成。
- 卡片要素：任务名称、任务标签、任务详情、任务耗时、创建时间、更新时间、任务类别。
- 关键启发：
  - 卡片第一行必须是人类可读的标题，而不是数据库 ID。
  - 标签、优先级、状态和日期形成视觉层级。
  - 仪表盘负责总览，Kanban 负责日常操作。

### 2. 学习进度甘特图（实时数据）

- 链接：https://www.feishu.cn/base/YvU3bTIYiaR7CtsK29EcaPNQnod
- 开发者：飞书科技
- 结构：
  - 进度跟踪实时看板
  - 学习小组/任务甘特图
  - 任务列表
- 关键启发：
  - Topic 深入工作台可以同时提供 Kanban、甘特图和明细表。
  - 学习计划需要开始时间、结束时间、状态和分组。

### 3. 2025个人成长复盘

- 链接：https://www.feishu.cn/base/CIPHbLnYka6BFfswmaUc4Lo7nkg
- 开发者：飞书科技
- 关键启发：
  - 阅读、学习时长、OKR 和成长数据可以放在总览仪表盘。
  - 个人成长型工作台应强调趋势和复盘，而不是企业项目管理字段。

### 4. 读书笔记

- 链接：https://www.feishu.cn/base/bascn7XOgukelZ5SBw6ZNmdBI9c
- 开发者：飞书科技
- 关键启发：
  - 卡片、表格、表单三种视图切换。
  - 阅读内容、摘抄、评分等字段结构化。
  - 手机快速录入使用表单比直接编辑表格更合适。

### 5. 新媒体播客内容创作管理

- 链接：https://www.feishu.cn/base/QBMhbNDm9aQkrnsmLl3cV071nbf
- 开发者：飞书科技
- 关键启发：
  - 创作流程应明确为选题、大纲、录制/写作、剪辑、发布。
  - 选题状态、渠道、粉丝数据和排期分别管理。
  - 创作工作台适合 Kanban + Gantt/Calendar + 数据仪表盘。

## GitHub 调研结论

GitHub 上搜到的飞书 Base 工作台项目大多成熟度较低：

- `haoyuyou50-star/feishu-workbench-template`：约 0 stars。
- `Techdoll00/feishu-ai-knowledge-base`：约 0 stars。
- `xignzuan5/feishu-base-live-dashboard`：约 0 stars。
- `zhochunl/bitable-dashboard-radar-plugin`：约 0 stars。

这些项目可以参考实现方式，但不适合作为视觉和交互标准。

当前更可靠的参考来源是飞书官方模板中心。

## 当前我们看板的最大问题

不是颜色，也不是卡片圆角，而是主字段设计错误。

现在 Topics、Questions、Drafts 等表的主字段是技术 ID：

- `topic-47acbe913f95`
- `question-...`
- `draft-...`

飞书 Kanban 卡片会强制把主字段放在第一行。因此无论怎样美化，卡片最显眼的都是技术编号，无法像官方模板一样显示“任务名称”。

## 正确卡片结构

### 主题深入卡片

```text
主题名称
[类型] [状态] [下一步]
一句话描述
最近更新时间
```

### 研究问题卡片

```text
问题
[优先级] [状态] [问题性质]
研究结论摘要
```

### 创作稿件卡片

```text
稿件标题
[内容类型] [状态]
学习档案 / 内容文档
最近更新时间
```

## 数据模型修正建议

用户表应把人类可读标题设为飞书主字段：

| 表 | 主字段建议 | 技术 ID |
|---|---|---|
| Topics | 主题名称 | Topic ID 隐藏 |
| Notes | 标题 | Note ID 隐藏 |
| Questions | 问题 | Question ID 隐藏 |
| Sources | 标题 | Source ID 隐藏 |
| Thoughts | 标题 | Thought ID 隐藏 |
| Evidence | 标题 | Evidence ID 隐藏 |
| Drafts | 标题 | Draft ID 隐藏 |
| Reviews | 标题 | Review ID 隐藏 |

系统表可继续使用 ID 主字段。

## 推荐落地方式

1. 新建用户表版本，主字段使用标题。
2. 保留原表作为 Agent 数据层。
3. 用同步任务把原表数据投影到用户表。
4. Kanban 和 Dashboard 只读取用户表。
5. 稳定后再决定是否迁移 Agent 写入目标。

或者，在确认主字段无法修改后，创建一个精简的“工作台投影表”，而不是继续在现有技术表上硬做样式。

## 下一步 UI 蓝图

### 收集箱

- Dashboard：输入、待执行、失败。
- Kanban：待确认、处理中、已完成、失败。
- 表单：手机快速录入。

### 主题深入

- Dashboard：活跃主题、开放问题、证据数。
- Kanban：探索、研究、待创作、创作中、归档。
- 甘特图：研究周期。
- 详情：资料、笔记、问题、证据、复盘。

### 创作发布

- Kanban：大纲、初稿、审稿、制作、发布。
- 日历：发布时间。
- Dashboard：各平台发布数和内容类型分布。
