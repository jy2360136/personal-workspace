> **历史说明**：本文件保留 Phase 0 平台能力实测细节。早期“飞书通过 HTTP 调用 Local Agent”的架构建议已被否决，当前架构以 `docs/current/architecture.md` 为准：Local Agent 主动拉取飞书数据。
# 飞书 AI 能力与 OpenCode Go 接入验证报告

- 日期：2026-11-30
- 阶段：Phase 0
- 验证人：Codex / Local Agent
- 结论：**飞书原生 AI 不能直接接入 OpenCode Go；通过飞书自动化 HTTP 请求转交 Local Agent 的路径可行，建议采用方案 B。**

## 1. 验证目标

依据 `prd.md`，回答以下问题：

1. 多维表格 AI 字段、自动化和工作流是否允许接入外部模型。
2. 是否支持 API Key、兼容接口或自定义模型配置接入 OpenCode Go。
3. 若支持，能否在飞书原生多维表格内完成总结、提取、分类、标签生成。
4. 若不支持，能否通过自动化 HTTP 请求、开放平台 API 或其他合规方式交给 Local Agent。
5. 个人飞书账号下的权限、功能和费用限制。

## 2. 测试环境

| 项目 | 结果 |
|---|---|
| 飞书官方 CLI | `@larksuite/cli@1.0.100` |
| CLI 应用 | `cli_ab87348928f89cb1`（飞书个人账号） |
| CLI 健康检查 | `doctor ok=true`，用户身份与机器人身份均 ready |
| 测试 Base | `PLw6bVKjmaG4nxsYjqzcdQ61nHd` |
| 测试表 | `AI字段验证` / `tblYZQ01B2AbJ0En` |
| OpenCode Go | `https://opencode.ai/zen/go/v1` |
| 测试模型 | `deepseek-v4.1-flash` |
| 协议 | OpenAI Responses API |
| 当前体系 | CCSwitch 提供的 OpenCode Go 套餐 |

## 3. 实测结果矩阵

| 能力 | 实测 | 结论 |
|---|---|---|
| 飞书 CLI 安装、应用创建、OAuth | 通过 | 个人账号可完成授权 |
| Base 创建、表/字段/记录读写 | 通过 | 基础数据能力可用 |
| AI 字段模型选择 | 通过 | 只能选择飞书提供的内置模型 |
| AI 字段自定义 OpenCode Go | 未发现入口 | 无自定义 Base URL/API Key |
| 原生 AI 自动化动作 | 通过 | `GenerateAiTextAction` 实际运行并回写成功 |
| AI 分析/分类动作定义 | 通过 | `AIAnalysisAction`、`AIClassificationBranch` 在官方 schema 中存在 |
| 原生 AI 动作指定外部模型 | 未发现入口 | 配置仅含 Prompt、分析任务等，不含 provider/model/key |
| HTTP 请求动作定义 | 通过 | `HTTPClientAction` 支持 URL、Header、Body、JSON 响应映射 |
| HTTP 请求运行 | 通过 | 飞书成功请求 httpbin 并回写响应 URL |
| OpenCode Go 模型列表 | 通过 | `/models` 返回 `deepseek-v4.1-flash` 等模型 |
| OpenCode Go 文本生成 | 通过 | `/responses` 返回 `OK`，计费源为 `go` |
| Local Agent Bridge | 通过 | JSON 与 form-urlencoded 两种入参均通过测试 |

## 4. 飞书原生 AI 能力结论

### 4.1 AI 字段模型不可自定义

在个人飞书账号的多维表格字段配置中，实际看到：

- Auto
- GLM-5.3
- MiniMax-M3
- Doubao-Seed-2.0-Lite
- 字段捷径中心内的其他内置模型/能力

界面提示“模型按点数消耗由高到低排列”，说明模型由飞书托管并按点数计费。未发现：

- 自定义 Base URL
- 自定义 API Key
- 自定义 HTTP 模型网关
- OpenCode Go 套餐绑定入口
- 自定义模型供应商

字段捷径中心存在“自定义 AI 自动填充”，但这里的“自定义”指自定义 Prompt/填充规则，不是自定义模型供应商。

### 4.2 自动化 AI 动作同样不暴露外部模型配置

官方工作流 schema 和实际创建结果均表明：

- `GenerateAiTextAction`：配置为 Prompt。
- `AIAnalysisAction`：配置为分析任务、数据范围、输出要求。
- `AIClassificationBranch`：配置为分类 Prompt、类别与分支。
- 未发现 `provider`、`model`、`base_url`、`api_key` 等字段。

因此可以判定：**飞书原生 AI 字段和原生 AI 自动化动作不能直接使用 OpenCode Go 模型服务。** 该结论基于当前个人账号实际界面、官方 API schema 和实际工作流定义，不排除未来飞书开放新能力。

### 4.3 原生 AI 实际运行结果

创建并启用了“Phase0 原生AI运行验证”工作流 `wkfg6UGZXBEJ0ya0`：

```text
输入：飞书原生 AI 运行验证：今天项目进展顺利，主要风险是模型调用额度和权限配置。
输出：飞书原生AI运行验证项目当日进展顺利，当前主要风险为模型调用额度及权限配置问题。
```

说明飞书原生 AI 的总结类任务可直接在自动化内完成，但使用的是飞书内置模型。测试完成后工作流已停用。

## 5. 飞书 HTTP 外部调用结论

### 5.1 工作流定义

实测创建的工作流 `wkfj07Z4S5Lc58iw` 包含：

1. `AddRecordTrigger`
2. `HTTPClientAction`，GET `https://httpbin.org/get`
3. `SetRecordAction`，把 `$.http_1.body.url` 回写到“输出文本”

### 5.2 运行结果

启用工作流后新增一条记录，最终读回：

```text
输入文本：Phase0 HTTP运行验证
输出文本：https://httpbin.org/get
```

这证明飞书自动化不仅能保存 HTTP 步骤定义，还能在云端实际发起外部请求并消费 JSON 响应。测试完成后工作流已停用。

### 5.3 外部模型接入判断

- **原生 AI 动作**：不能直接指定 OpenCode Go。
- **HTTP 请求动作**：可以携带自定义 URL、Header 和 Body，因此技术上可以向 OpenCode Go 的兼容接口或 Local Agent 发起请求。
- **直接让飞书工作流调用 OpenCode Go**：技术上可做，但不建议作为主方案。原因是 API Key 会进入飞书工作流配置，且缺少完整的长任务、重试、限流、审计和敏感信息保护能力。

## 6. OpenCode Go 实测结论

### 6.1 模型列表

`GET https://opencode.ai/zen/go/v1/models` 成功，返回模型包含：

- `deepseek-v4.1-flash`
- `deepseek-v4-pro`
- `glm-5.3`
- `minimax-m3`
- 其他模型

### 6.2 Responses API

`POST /responses` 使用 `model=deepseek-v4.1-flash` 调用成功，返回状态 `completed` 和文本 `OK`。

关键发现：

1. OpenCode Go 要求 `x-opencode-session` 请求头；缺失时返回 `MissingSessionID`。
2. 默认 `Python-urllib/*` User-Agent 被 Cloudflare 以 1010 拒绝；适配器必须设置稳定、可识别的 User-Agent。
3. 响应可能是 `reasoning + message` 组合，适配器需要从 `output[].content[].output_text` 提取正文。
4. 过小的 `max_output_tokens` 可能只产生 reasoning 而没有最终文本，生产默认值应至少为 256，推荐 512。

这些约束已经封装在 `src/phase0_agent/adapter.py` 中。

## 7. 权限、费用和限制

### 已确认

- 个人飞书账号可创建应用、完成 OAuth。
- 可授予 Base 创建/读取/更新、字段、记录、工作流等权限。
- AI 字段和自动化在个人 Base 中可用。
- AI 模型使用飞书点数计费。
- OpenCode Go 响应中返回 `billing_source: go` 和 token 用量信息。

### 尚未穷尽验证

- 不同企业套餐对 AI 字段/自动化点数的具体额度。
- 飞书 HTTP 动作的超时、重试、响应体大小和并发限制。
- 个人账号长期 refresh token 在无人值守场景下的稳定性。
- OpenCode Go 套餐的完整配额、并发和故障转移表现。
- 公开网关下的端到端延迟与成本。

这些应在正式开发的小流量灰度阶段继续测量。

## 8. 架构决策

选择 **方案 B / B1**：

```text
飞书多维表格
  -> AddRecordTrigger / ButtonTrigger
  -> HTTPClientAction
  -> 受保护的 Local Agent Bridge
  -> Model Adapter
  -> OpenCode Go /responses
  -> 结构化结果返回
  -> SetRecordAction 回写飞书
```

飞书继续负责数据存储、任务管理、展示与交互；AI 文本处理由 Local Agent 调用现有 OpenCode Go 方案完成。

详细 ADR 见 `docs/architecture-decision.md`。

## 9. 未完成边界

本次验证了：

- 飞书原生 AI 实际运行。
- 飞书 HTTP 实际外部请求与回写。
- Local Agent Bridge 本地运行。
- Local Agent -> OpenCode Go 实际模型调用。

由于测试时未搭建公网 HTTPS 入口，**“飞书云端 -> 公网 Local Agent Bridge -> OpenCode Go”完整生产链路尚未整体运行**。正式部署时必须补齐安全网关、鉴权、限流、超时、异步任务和回写幂等机制。

## 10. 证据文件

- `docs/evidence/phase0-evidence.json`：脱敏后的关键实测证据。
- `src/phase0_agent/adapter.py`：OpenCode Go Model Adapter。
- `src/phase0_agent/bridge.py`：飞书到 Local Agent 的 HTTP Bridge。
- `examples/feishu_workflow.template.json`：飞书工作流模板。
- `scripts/verify_phase0.py`：可重复执行的验证脚本。
- `tests/`：离线单元测试。