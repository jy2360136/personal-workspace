# 飞书机器人与本地视频完整工作流验证

## 失败原因

腾讯云机器人服务用户对 `/opt/personal-ai-os-bot/tmp` 没有写权限，导致两条真实手机消息在写入 Inbox 前失败。

修复：

- 创建并把 `/opt/personal-ai-os-bot/tmp` 所有权改为 `personalaios`
- systemd `ReadWritePaths` 增加该目录
- 失败消息不再写入 message_id 去重状态
- ASR 子进程显式使用 UTF-8，修复 Windows GBK 解码崩溃

## 重新处理真实消息

### 文字灵感

- Inbox record：`reczz28gD36a7JQh`
- 结果：OpenCode Go 整理成功，输出 576 字
- 机器人已私聊回复整理结果
- Inbox 状态：已归档

### B 站视频

- 原始链接：https://b23.tv/TFIH5p1
- 视频标题：OAuth 2.0 不是认证协议：真正回答「你是谁」的是 OIDC
- 作者：简单-编程
- 时长：858.925 秒
- Inbox record：`reczz28gD3SbKOuM`
- Job ID：`bot-3a94b6c92ea4`
- Job Status：completed
- Progress：100
- 音频：下载成功，20618699 bytes
- ASR：local_qwen3_asr
- 字幕文档：https://my.feishu.cn/docx/ENXJd2VOToYTZFxt9Wxc79otn4c
- 分析文档：https://my.feishu.cn/docx/LU8sddKenoI5otxplRtc2Kp5nJd
- Source ID：bilibili-BV14teJ6sEzR_p1
- Sources 已写回
- 分析文档已修正为不显示虚假时间戳

## 服务状态

- 腾讯云 personal-ai-os-bot：active / enabled
- 飞书 WebSocket：connected
- 缠论后端 jy-chan-backend：active
- Nginx：active
- MariaDB：active
- 健康检查：{"status":"ok"}

## 自动化测试

- 37 项通过
- 覆盖 Bot 路由、失败状态、Base 身份、ASR 子进程、音频恢复复用、无时间戳分析和完整视频流水线
