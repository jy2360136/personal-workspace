# 实施计划

1. 审计 Inbox、Agent Jobs、Sources、Notes、Questions、原型表和设备表。
2. 删除明确测试记录，保留新消息和当前设备。
3. 启动 Local Agent，处理 pending 视频任务。
4. 修复运行中发现的权限、编码、超时、空响应和状态竞争问题。
5. 验证字幕、分析、Sources、Notes、Questions。
6. 编写 PRD 差距分析并运行完整测试。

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
