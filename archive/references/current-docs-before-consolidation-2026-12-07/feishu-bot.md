# 飞书机器人

- 更新日期：2026-12-01
- 当前状态：腾讯云常驻运行；真实手机文字与视频链接端到端验证通过
- 最终部署目标：腾讯云常驻轻量机器人，家里电脑只处理视频重任务

## 为什么不能继续跑在家里电脑

家里的 WebSocket 监听器只适合开发验证。电脑关机时机器人不会响应，因此不满足手机随时发送、即时 AI 整理和入库的需求。

最终架构：

```text
手机飞书机器人
  -> 腾讯云常驻机器人（文字 + 路由）
  -> OpenCode Go
  -> Inbox / Agent Jobs
  -> 家里电脑开机后处理视频重任务
```

腾讯云机器人不需要 GPU，也不需要公网入站端口；它主动通过飞书 WebSocket 接收事件，因此不会影响现有 Nginx、缠论服务和数据库。

## 腾讯云部署隔离

- 目标目录：`/opt/personal-ai-os-bot`
- systemd 服务：`personal-ai-os-bot`
- 独立用户：`personalaios`
- 配置文件：`/etc/personal-ai-os-bot/config.local.json`
- 环境文件：`/etc/personal-ai-os-bot/bot.env`
- 飞书 CLI 凭证：`/home/personalaios/.lark-cli/config.json`
- 不修改 `/opt/jy_chan`
- 不修改现有 Nginx 和数据库

部署包和脚本：

- `scripts/package-feishu-bot.ps1`
- `scripts/deploy-feishu-bot-tencent.ps1`
- `scripts/linux/install-feishu-bot.sh`
- `scripts/linux/personal-ai-os-bot.service`

## 租户权限与身份

机器人应用已经被加入 Base 并授予编辑权限。

飞书开放平台已开通以下多维表格 tenant scopes：

- `base:field:read`
- `base:record:create`
- `base:record:read`
- `base:record:update`
- `base:table:read`

`base +field-list --as bot` 已实测成功。机器人现在使用应用身份写表，不依赖个人用户 OAuth。权限页明确说明“应用将以自身名义使用权限，不会访问个人数据”。

## AI 额度

机器人复用项目现有 `OpenCodeGoAdapter`：

- API Key：部署时注入云端密钥环境变量 `OPENCODE_GO_API_KEY`
- 模型：`OPENCODE_GO_MODEL`
- 消耗：用户自己的 OpenCode Go 套餐
- 不使用：飞书原生 AI 点数
- Key 不写入飞书、消息、日志或仓库

家里电脑关机不影响文字 AI 处理和 Base 写入；只有视频下载、ASR 和深度分析需要等家里电脑开机。

## 路由规则

- 普通文字：写 Inbox + Thoughts；OpenCode Go 可用时即时整理。
- Bilibili / YouTube URL：写 Inbox，并创建 `视频处理` Agent Job，状态 `pending`。
- 微信公众号 URL：写 Inbox，并创建 `文章分析` Agent Job，状态 `pending`。
- `研究：...`：创建 Research Job。
- `创作：...`：创建 Creation Job。
- `周报` / `月报` / `知识缺口` / `主题建议`：创建 Review Job。
- `主题关系` / `观点演变` / `学习路径`：创建专题复盘 Job。
- 默认仅私聊和白名单发送者。
- 使用 `message_id` 去重。
- 机器人事件通过 WebSocket 长连接接收，不需要公网回调。

## 当前运行状态

### 云端运行验证

- 腾讯云服务：`personal-ai-os-bot`
- 状态：`active`
- 开机自启：`enabled`
- 飞书 WebSocket：`connected`
- Bot identity：`ready`
- Bot identity 直接写入 Inbox：成功，测试记录已清理
- 腾讯云调用 OpenCode Go：返回“模型连接成功”
- 现有 `jy-chan-backend`、Nginx、MariaDB：均保持 active
- 现有 Nginx 健康检查：`{"status":"ok"}`
- 旧 Phase 0/1/2 测试数据已清理，Inbox 仅保留真实内容
- 家里 Local Agent：后台轮询运行中

## 真实端到端验证

### 手机文字灵感

- 原始消息已写入 Inbox。
- OpenCode Go 完成整理，输出 628 字。
- 机器人已私聊回复整理结果。
- Inbox record：`reczz28gDmHR5SvG`

### 手机 B 站视频链接

- 原始链接：`https://b23.tv/ZESilNZ`
- Inbox record：`reczz28gDndxL6ML`
- Agent Job：`bot-a528bb08e9bc`
- 视频：9 分 26 秒，Bilibili，作者“雨淋淋123”
- 平台无可用字幕，因此按规则下载音频并调用本地 Qwen3-ASR。
- Job 状态：`completed`，Progress 100
- 字幕文档：https://my.feishu.cn/docx/VABrdTlmvoV1Hrx4dBwc1HNAnHc
- 分析文档：https://my.feishu.cn/docx/T9JXdwPV0oJU8nx7EwxcUMIJnMe
- Source ID：`bilibili-BV1tJyLzDExi_p1`
- Notes：6 条
- Questions：5 条

### OpenCode Go 长文本分析

- 长转写分析使用 `8192` 输出 token。
- 请求超时使用 `180` 秒。
- 空输出标记为可重试，不再直接进入不可恢复失败。

## 部署流程

首次部署或更新：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\deploy-feishu-bot-tencent.ps1
```

部署后检查：

```bash
systemctl status personal-ai-os-bot
journalctl -u personal-ai-os-bot -n 100 --no-pager
```

然后在手机飞书私聊机器人发送一条灵感，确认 Inbox 写入和 AI 整理；再发送一条 Bilibili / YouTube 链接，确认 Agent Job 创建。

## 当前限制

- 暂不处理图片、语音、文件和群聊。
- 视频处理仍依赖家里电脑开机。


本轮 Phase 3～5 更新后，腾讯云机器人已重新部署；视频、ASR、研究、创作和复盘重任务仍由家里 Local Agent 领取。



