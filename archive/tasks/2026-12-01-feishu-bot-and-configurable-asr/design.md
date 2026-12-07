# 设计

## 设备角色

- 家里高性能 Windows：唯一长期运行的 Local Agent，负责飞书轮询、视频下载、本地 ASR、模型分析和回写。
- 公司低性能笔记本：只安装飞书客户端或使用网页，不安装 Qwen3-ASR，不作为 Agent 执行设备。
- 手机：通过飞书私聊机器人输入内容。

## ASR 切片

- 默认目标 180 秒，最大 240 秒。
- 切点前后搜索 8 秒最低能量位置。
- 相邻块保留 2 秒重叠，下一块携带 120 字 context。
- 配置优先级：环境变量 > config/local.json > 代码默认值。
- 未来升级显卡后，可只修改环境变量提高目标/最大切片和显存比例。

## 飞书机器人

```text
手机飞书私聊
  -> 自定义应用机器人
  -> im.message.receive_v1
  -> lark-cli WebSocket event bus
  -> FeishuBotListener
  -> 发送者白名单 / 私聊限制 / message_id 去重
  -> 视频 URL：Inbox + Agent Jobs(video pending)
  -> 普通文字：Inbox + OpenCode Go 整理
  -> 机器人回复处理结果
```

使用 WebSocket 长连接，不需要公网 IP 或 webhook。

## AI 额度

机器人不调用飞书原生 AI。文字整理沿用现有 Model Adapter，从本机 `.env` 读取 `OPENCODE_GO_API_KEY`，因此消耗用户自己的 OpenCode Go 额度。Key 不进入飞书、消息或日志。

## Base 写入身份

- 机器人事件和回复使用 bot identity。
- 多维表格写入继续使用用户 OAuth，因为当前机器人不是 Base 协作者。
- Windows 上关闭 DPoP 新凭证模式，避免 TPM/CNG 签名失败；凭证仍保存在本机忽略目录。

## 风险

- 用户 OAuth 失效时机器人能收到消息，但表格写入会失败并回复错误。
- 机器人默认不接受群聊，发送者白名单为空时允许所有私聊用户，生产必须配置白名单。
- 飞书事件 bus 进程异常退出时需要自动重启。

## 架构修正（用户澄清后）

- 当前本地 WebSocket 监听器不满足“家里电脑关机时手机仍可用”的目标。
- 目标拆分为：
  - 常驻轻量云机器人：接收私聊、调用 OpenCode Go、写入 Inbox。
  - 家里电脑：开机后处理视频下载、ASR、深度分析和回写重任务。
- 零服务器替代方案只有飞书原生 AI/自动化，但不能接入 OpenCode Go，且消耗飞书点数。
- 云端机器人部署尚未完成，等待确定云服务承载方式。
