# ADR-0001：飞书原生 AI 与 Local Agent 的分工

- 状态：Accepted
- 日期：2026-11-30
- 决策：采用方案 B（B1：飞书触发 HTTP -> Local Agent -> OpenCode Go -> 回写飞书）

## 背景

PRD 要求验证飞书多维表格原生 AI 字段、自动化和工作流能否直接使用 OpenCode Go。Phase 0 实测结论为：

- 原生 AI 字段只能选择飞书内置模型。
- 原生 AI 自动化动作不能配置外部 provider、model、Base URL 或 API Key。
- 自动化 HTTP 请求可以实际调用外部服务并回写多维表格。
- OpenCode Go 提供 OpenAI Responses 兼容接口，可通过 Local Agent 调用。

## 决策

### 飞书承担

- 多维表格中的原始数据存储。
- 任务触发：新增记录、按钮、定时等。
- 状态字段、处理进度和人工复核。
- 展示 AI 输出、失败状态和重试入口。
- 通过 `HTTPClientAction` 调用 Local Agent。
- 通过 `SetRecordAction` 回写结果。

### Local Agent 承担

- 接收飞书 HTTP 任务。
- 使用 `ModelAdapter` 解耦模型供应商。
- 调用 OpenCode Go `/responses`。
- 对视频、字幕、章节、知识点等长任务提供异步调度。
- 处理超时、重试、限流、幂等、日志和审计。
- 将结构化结果回写飞书或返回给工作流。

### 模型供应商承担

- 通过 Model Adapter 调用。
- 当前实现：`OpenCodeGoAdapter`。
- 后续可增加其他兼容供应商，不改变飞书侧工作流语义。

## 数据流

```text
Base 新增记录
  -> AddRecordTrigger
  -> HTTPClientAction(form-urlencoded + Bearer Bridge Token)
  -> Local Agent Bridge
  -> ModelAdapter.generate_text()
  -> OpenCode Go /responses
  -> JSON { ok, text, model, response_id, usage }
  -> SetRecordAction 写入 AI 结果字段
```

## 为什么不直接让飞书调用 OpenCode Go

技术上飞书 HTTP 动作可以携带 Authorization 和自定义 Body，但存在以下问题：

1. OpenCode Go API Key 会进入飞书工作流配置，扩大泄露面。
2. 无法保障长视频和字幕任务的超时、重试与异步执行。
3. 缺少统一的限流、成本追踪、失败恢复和审计。
4. 难以在多个模型供应商之间替换。
5. 飞书响应映射能力有限，不适合复杂结构化结果和错误处理。

因此，直接把 OpenCode Go Key 放进飞书工作流只适合一次性演示，不作为生产方案。

## 后果

### 正面

- 飞书原生 AI 能力仍可用于轻量总结、分类和标签，节省 Local Agent 调用。
- 复杂任务统一走 Local Agent，便于扩展和治理。
- 模型供应商可替换，飞书数据结构保持稳定。
- API Key 不进入飞书。

### 负面

- 需要维护一个可从飞书访问的 Local Agent 入口。
- 需要公网 HTTPS 网关、身份认证和限流。
- 需要处理异步任务状态和回写幂等。
- 需要监控飞书工作流和 Local Agent 两侧的失败。

## 安全要求

1. Bridge Token 与 OpenCode Go Key 分离。
2. Bridge 默认只监听 loopback，公网入口必须 TLS。
3. 飞书只保存短期 Bridge Token，不能保存模型 Key。
4. 对请求体、响应体、Header 和字段做长度限制。
5. 记录 request_id、record_id、耗时、状态和错误码，不记录原始敏感内容。
6. 用 record_id + action_id 实现幂等，避免重复回写。
7. 对长任务返回 task_id，不阻塞飞书 HTTP 请求。

## 替代方案

### 方案 A：飞书原生 AI 直接接 OpenCode Go

当前不具备条件：没有外部模型供应商配置入口。若飞书未来开放自定义模型，应重新评估并在轻量任务中优先使用。

### 方案 B2：飞书 HTTP 直接调用 OpenCode Go

可作为临时验证，不推荐生产使用，原因是密钥暴露和缺少 Local Agent 治理。

### 方案 C：完全由 Local Agent 轮询飞书

可行且安全，但延迟和请求量更高，适合作为 HTTP 入站不可用时的降级方案。