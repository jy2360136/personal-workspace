# Phase 0 验证结论

- 验证日期：2026-11-30
- 飞书 CLI：`@larksuite/cli@1.0.100`
- OpenCode Go：`https://opencode.ai/zen/go/v1`
- 模型：`deepseek-v4.1-flash`

## 已验证能力

| 能力 | 结果 |
|---|---|
| 个人飞书账号 OAuth | 通过 |
| 多维表格创建 | 通过 |
| 字段创建 | 通过 |
| 记录创建、读取、更新 | 通过 |
| 云文档创建、追加、读取 | 通过 |
| Inbox 最小结构 | 通过 |
| Agent Jobs 最小结构 | 通过 |
| Agent Devices 最小结构 | 通过 |
| Local Agent 主动拉取记录 | 通过 |
| OpenCode Go Models/Responses | 通过 |
| 模型整理结果回写飞书 | 通过 |
| 飞书原生 AI 字段 | 可用，但只能选择内置模型 |
| 飞书原生 AI 自动化 | 可用，但无外部模型供应商配置 |
| 飞书自动化 HTTP 请求 | 可作为平台能力，但当前架构不依赖 |

## 关于飞书原生 AI

实测 AI 字段模型下拉包含 Auto、GLM-5.3、MiniMax-M3、Doubao-Seed-2.0-Lite 等内置模型，未发现 OpenCode Go、自定义 Base URL 或自定义 API Key 入口。

实际运行的 `GenerateAiTextAction` 可完成总结并回写，但工作流配置中没有模型供应商、模型名、Base URL 或 API Key 字段。

结论：飞书原生 AI 不能直接接入 OpenCode Go。该能力可用于可选轻量任务，但不是本项目核心依赖。

## 关于 Local Agent

Local Agent 通过飞书 CLI 主动读取待处理记录，调用 Model Adapter，再把结果、状态和处理时间写回。端到端测试处理了两条测试记录，均成功完成。

这符合 PRD 路径 B，也避免了公网回调、内网穿透和飞书访问本地电脑的问题。

## 关于 OpenCode Go

- `/models` 返回 `deepseek-v4.1-flash` 等模型。
- `/responses` 实际调用成功。
- 请求需要 `x-opencode-session`。
- 默认 Python User-Agent 可能被 Cloudflare 拦截，Adapter 已设置稳定 User-Agent。
- 响应需要从 `output[].content[].output_text` 提取正文。

## 已知限制

- 原生 AI 的内置模型计费按飞书点数计算，完整额度未穷尽测试。
- 飞书自动化 HTTP 动作的超时、重试、响应大小和并发限制未做压力测试。
- 当前只完成单表拉取式文本整理原型，不等于完整 Agent Jobs 调度。
- 视频、字幕和 ASR 属于 Phase 2，尚未实现。

## Phase 1 进入条件

Phase 1 开工前需要基于现有 Agent Jobs / Agent Devices 字段实现并测试：

1. Device UUID 注册。
2. 任务轮询与领取。
3. Claim Token。
4. 心跳和租约。
5. 检查点写入与恢复。
6. 旧执行者失效保护。
7. 并发领取残余风险测试。