# 实施计划

1. 增加 ASR 切片环境变量覆盖并确认默认 180/240 秒。
2. 增加飞书机器人配置、事件解析、路由、去重和回复。
3. 增加文字 Inbox 处理与视频 Agent Job 创建。
4. 增加 bot CLI 和后台启动脚本。
5. 更新 project-status、system-overview、architecture、operations、feishu-bot 和 ASR 文档。
6. 运行单元测试、事件预检、Python 编译和工作区卫生检查。
7. 用户完成飞书 OAuth 后，启动监听并做真实手机消息验证。

## 当前进度

- ASR 配置化、默认 180/240 秒和文档已完成。
- 飞书机器人监听、路由、去重、白名单、回复和 OpenCode Go 文字整理已实现。
- 机器人已成功创建私聊。
- 事件预检、37 项测试、Python 编译和工作区卫生检查通过。
- 等待用户完成重新 OAuth 后验证真实手机消息写入表。

## 完成结果

- 腾讯云机器人已部署到 `/opt/personal-ai-os-bot`，systemd active/enabled，飞书 WebSocket connected。
- 真实手机文字灵感已由 OpenCode Go 整理并写回 Inbox，机器人已回复。
- 真实手机 B 站视频已创建 Job `bot-3a94b6c92ea4`。
- 家里电脑完成视频下载、本地 Qwen3-ASR、分析和飞书写回，Job completed / Progress 100。
- 字幕文档：https://my.feishu.cn/docx/ENXJd2VOToYTZFxt9Wxc79otn4c
- 分析文档：https://my.feishu.cn/docx/LU8sddKenoI5otxplRtc2Kp5nJd
- 修复腾讯云 tmp 权限、失败消息去重、Windows ASR 子进程 UTF-8、音频恢复复用和无时间戳分析渲染。
- 37 项自动化测试和工作区卫生检查通过。
