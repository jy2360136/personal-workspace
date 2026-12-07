# Source、Note、Question 关联不一致

## 状态

已修复（2026-12-01）。

## 现象

- Notes 和 Questions 中部分记录有 `Job ID`，但 `Source ID` 为空。
- Video Pipeline 写入 Note/Question 时没有填充 `Source ID`。
- Source 的 `Note IDs`、`Question IDs` 也没有回写。
- 知识缺口分析生成的 Questions 没有 Job ID，因为它们来自 Topic/历史知识推演，而不是单一视频。

## 根因

- `FeishuVideoWriter` 使用 Job ID 作为任务幂等键。
- 写入 Note/Question 时只保存了 `来源 URL` 和 `Job ID`，遗漏了 `Source ID`。
- Source 只知道自身，没有回写派生 Note/Question ID。
- 当前关系由文本 ID 和 Knowledge Links 混合表达。

## 正确语义

- Job ID：处理事件编号，用于重试、幂等和审计，不应作为用户主关联。
- Source ID：内容来源编号，是 Note/Question 的正式知识来源。
- Source 派生 Note/Question：`Source ID` 必填。
- Topic/Review 推演 Question：允许没有单一 Source，但必须有 `Origin Type` 和 `Topic ID`。

## 修复方案

1. Video Writer 写入 Note/Question 时填入 `Source ID`。
2. 回写 Source 的 `Note IDs` 和 `Question IDs`。
3. 用户界面隐藏 Job ID，保留为系统审计字段。
4. Questions 增加 `Origin Type`：Source、Topic、Manual。
5. 批量回填现有视频 Note/Question 的 Source ID。
6. 清理并合并测试验证产生的内容。

## 验收结果

- 31 条 Notes 全部回填 Source ID。
- 21 条视频派生 Questions 回填 Source ID。
- 10 条主题推演 Questions 标记 `来源类型=主题推演`。
- 5 个 Sources 均回填 Note IDs、Question IDs 和学习档案。
- Sources、Notes、Questions 用户视图已隐藏 Job ID。

