# 飞书机器人与可配置 ASR 切片

## 需求

- 将 5 分钟长切片改为更安全的 3～4 分钟默认策略。
- 切片目标时长、最大时长、重叠、context、显存比例等全部可配置。
- 公司低性能笔记本只使用飞书，不作为 Local Agent 执行设备。
- 部署飞书机器人，允许手机私聊发送文字灵感或视频链接，自动写入 Inbox / Agent Jobs。
- 机器人 AI 使用用户自己的 OpenCode Go 套餐，不把 Key 写入飞书。
- 维护项目现状文档，防止代码逐步偏离早期 PRD。

## 非目标

- 机器人暂不处理图片、文件、语音和群聊。
- 不在公司笔记本安装本地 Qwen3-ASR。
- 不依赖公网回调或内网穿透。

## 验收标准

- 默认 ASR 目标 180 秒、最大 240 秒，并可通过配置或环境变量调整。
- 飞书机器人事件预检通过，能建立私聊。
- 文字消息写入 Inbox，并可使用 OpenCode Go 整理。
- Bilibili / YouTube 链接写入 Inbox 并创建视频处理 Job。
- 机器人有发送者白名单、私聊限制和消息去重。
- 项目现状文档覆盖当前架构、设备角色、模块状态和已知缺口。
- 自动化测试通过。

## 当前进度

- ASR 配置化、默认 180/240 秒和文档已完成。
- 飞书机器人监听、路由、去重、白名单、回复和 OpenCode Go 文字整理已实现。
- 机器人已成功创建私聊。
- 事件预检、37 项测试、Python 编译和工作区卫生检查通过。
- 等待用户完成重新 OAuth 后验证真实手机消息写入表。

## 架构修正（用户澄清后）

- 当前本地 WebSocket 监听器不满足“家里电脑关机时手机仍可用”的目标。
- 目标拆分为：
  - 常驻轻量云机器人：接收私聊、调用 OpenCode Go、写入 Inbox。
  - 家里电脑：开机后处理视频下载、ASR、深度分析和回写重任务。
- 零服务器替代方案只有飞书原生 AI/自动化，但不能接入 OpenCode Go，且消耗飞书点数。
- 云端机器人部署尚未完成，等待确定云服务承载方式。

## 腾讯云部署准备

- 飞书 OAuth 已恢复，用户与 Bot identity 均 ready。
- 机器人应用已加入 Base 并授予编辑权限。
- 已准备 `/opt/personal-ai-os-bot` 独立部署包、systemd unit 和腾讯云部署脚本。
- 不修改 `/opt/jy_chan`。
- 飞书 OAuth 已恢复，Base tenant scopes 已开通，OpenCode Go Key 已配置。
- SSH 已恢复，腾讯云代码与 systemd 服务已安装。
- Feishu App Secret 已安全初始化到服务器。
- `personal-ai-os-bot` 已 active/enabled，WebSocket 已连接，Bot identity 写表和 OpenCode Go 调用已验证。
- 只剩真实手机消息触发 Inbox / Agent Jobs 的最终验收。

## 部署准备验证

- 飞书用户和 Bot identity 均 ready。
- 机器人应用已成功加入 Base 协作者，权限 edit。
- 云部署包、Linux installer、systemd unit 和 Windows 部署脚本已准备。
- 37 项测试、编译检查和工作区卫生通过。
- 仍未完成云服务启动：SSH 私钥缺失，tenant scopes 未确认。

## 完成结果

- 腾讯云机器人已部署到 `/opt/personal-ai-os-bot`，systemd active/enabled，飞书 WebSocket connected。
- 真实手机文字灵感已由 OpenCode Go 整理并写回 Inbox，机器人已回复。
- 真实手机 B 站视频已创建 Job `bot-3a94b6c92ea4`。
- 家里电脑完成视频下载、本地 Qwen3-ASR、分析和飞书写回，Job completed / Progress 100。
- 字幕文档：https://my.feishu.cn/docx/ENXJd2VOToYTZFxt9Wxc79otn4c
- 分析文档：https://my.feishu.cn/docx/LU8sddKenoI5otxplRtc2Kp5nJd
- 修复腾讯云 tmp 权限、失败消息去重、Windows ASR 子进程 UTF-8、音频恢复复用和无时间戳分析渲染。
- 37 项自动化测试和工作区卫生检查通过。
