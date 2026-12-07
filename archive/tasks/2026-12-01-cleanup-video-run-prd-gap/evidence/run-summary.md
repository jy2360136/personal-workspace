# 清理与视频实跑结果

## 保留的真实内容

- Inbox 文字灵感：`reczz28gDmHR5SvG`
- Inbox 视频链接：`reczz28gDndxL6ML`
- Agent Job：`bot-a528bb08e9bc`

## 删除的测试数据

- 原型表 3 条。
- Inbox 3 条旧验证/端到端测试。
- Agent Jobs 8 条旧模拟与测试任务。
- Sources 4 条旧测试来源。
- Notes 5 条旧测试笔记。
- Questions 9 条旧测试问题。
- Agent Devices 保留，避免影响设备身份。

## 新视频处理

- 标题：主流二游厂商实力对比分析
- 链接：https://b23.tv/ZESilNZ
- 时长：9 分 26 秒
- 平台无可用字幕，调用本地 Qwen3-ASR
- Job：completed / Progress 100
- 字幕文档：https://my.feishu.cn/docx/VABrdTlmvoV1Hrx4dBwc1HNAnHc
- 分析文档：https://my.feishu.cn/docx/T9JXdwPV0oJU8nx7EwxcUMIJnMe
- Notes：6 条
- Questions：5 条

## 运行中修复

- 腾讯云机器人 tmp 目录权限。
- 失败消息不提前写去重状态。
- Windows ASR 子进程 UTF-8。
- 已有音频检查点复用。
- 本地 ASR 分析不显示虚假时间戳。
- OpenCode Go 长文本使用 8192 token、180 秒超时。
- 空响应进入 retry_pending。
- 心跳线程在任务终态写入前停止。
- 后台 Agent JSON 日志参数错误。
