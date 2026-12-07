# 测试数据清理、视频实跑与 PRD 差距

## 需求

- 删除多维表格中旧的测试数据，保留真实用户内容。
- 启动家里 Local Agent。
- 平台字幕优先；无字幕时调用本地 Qwen3-ASR。
- 完成视频下载、转写、分析、云文档和表格回写。
- 检查第一版 PRD 仍未完成的事项。

## 验收

- 旧 Phase 0/1/2 测试和上一轮测试内容删除。
- 新到的文字灵感和视频任务保留。
- 新视频 Job completed / Progress 100。
- 字幕与分析云文档可读取。
- PRD 差距清单写入 docs/current。

## 完成结果

- 旧 Phase 0/1/2 测试和上一轮端到端测试数据已从 Base 清理。
- 新文字灵感和新 B 站视频保留并处理完成。
- Job `bot-a528bb08e9bc` completed / Progress 100。
- 无平台字幕时正确进入本地 Qwen3-ASR。
- 字幕和飞书分析文档已写入。
- Sources 已更新，Notes 6 条，Questions 5 条。
- 修复 tmp 权限、失败消息去重、Windows UTF-8、音频复用、OpenCode 长输出、空响应重试和心跳覆盖终态。
- PRD 差距分析已写入 `docs/current/prd-gap-analysis.md`。
- 38 项自动化测试和工作区卫生检查通过。
