# 设计

## 数据语义

- “废弃来源”为 Source 级用户动作，只设置 `archived_at`，不删除 Source、RawMessage 或 AI 笔记。
- `source_dict()` 已优先根据 `archived_at` 返回 `user_state=discarded`，继续复用该状态机。
- API 使用 `POST /api/sources/{source_id}/discard`，重复调用返回幂等结果。

## 视觉效果

- 来源卡片图标：视频 PlayCircle、文章 FileText、随想 Lightbulb。
- 来源详情元信息：左侧类型标签，右侧上传时间；随想显示“个人随想”。
- 原文区域动作顺序：废弃、打开原文。
- 文稿标签由来源类型决定，不使用视频语义覆盖所有来源。

## 历史数据

- `src_df08c660e5d648fda4c2` 是 `BV1demo` 演示来源，无真实 URL、无 Job。
- 同主题真实来源 `src_40648f649a3c44c59217` 已有 3546 字字幕与 21 条 AI 笔记。
- 将演示来源软废弃，避免继续污染已处理视图。
