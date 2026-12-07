# 实施计划

## 阶段 1：数据语义修正

- [x] Note/Question 回填 Source ID。
- [x] Source 自动回写 Note IDs 和 Question IDs。
- [x] Job ID 从用户视图隐藏。
- [x] Question 增加来源类型：视频 / 文章 / 主题推演 / 手工。
- [x] 字幕与分析合并为单一学习档案。

## 阶段 2：输入意图与收集箱

- [ ] 增加输入意图：想法、学习待办、研究素材、创作素材。
- [ ] 普通链接默认进入待确认，不自动创建 Topic。
- [ ] 学习待办不自动运行 ASR 和主题分析。
- [ ] 失败和重试仅在收集箱中展示。

## 阶段 3：三个工作台

- [x] 收集箱 Dashboard + 收集看板。
- [~] 主题深入 Dashboard + 主题深入看板已完成，详情交互待增强。
- [~] 创作发布 Dashboard + 创作发布看板已完成，版本/发布流程待增强。
- [x] Topic 已完成/归档不出现在活跃主题视图。
- [ ] Next Action 内嵌到三个工作台。

## 阶段 4：文章 Pipeline

- [ ] 接入 Trafilatura。
- [ ] 正文抽取失败时记录原因。
- [ ] 可选手工选择 Jina Reader 回退。
- [ ] 生成 Source、学习档案、Notes 和 Questions。
- [ ] 不自动创建 Topic。

## 阶段 5：创作与发布

- [ ] 大纲人工确认后继续。
- [ ] 稿件版本。
- [ ] 视频口播稿、分镜和成片任务。
- [ ] B站/小红书/抖音发布前人工审核。

## 验证

- Agent 离线时仅 Inbox + pending Job，无 Source 和文档。
- Agent 上线后只生成一份学习档案。
- Source、Note、Question 双向可追溯。
- 用户未确认时不创建 Topic。
- 封存 Topic 不出现在活跃看板。




