# Phase 0：飞书底座与 Local Agent 连接

## 需求

- 按完整 PRD `Personal_AI_OS_PRD_V1.md` 推进 Phase 0。
- 确认飞书 CLI 安装、认证、权限和基本读写能力。
- 实测飞书原生 AI 是否可接入 OpenCode Go。
- 建立 Inbox、Agent Jobs、Agent Devices 的最小数据结构。
- 实现可迁移的 Local Agent 拉取式读写原型。
- 换电脑后可以通过固定脚本完成安装、飞书 OAuth、配置和运行。
- 按项目目录规范重组仓库，区分 current/work/archive。

## 非目标

- 不实现视频下载、字幕抓取、ASR。
- 不实现 Phase 1 的跨设备租约、心跳和接管。
- 不实现复杂知识图谱、研究和创作模块。
- 不建设独立 Web 前端。

## 验收标准与结果

- [x] 新电脑可执行固定 bootstrap 流程安装依赖和创建环境。
- [x] `phase0-agent connect` 可检查或完成飞书授权。
- [x] Local Agent 能主动读取飞书待处理记录，调用 OpenCode Go，并回写结果。
- [x] 飞书不会被要求主动访问本地 Agent。
- [x] 密钥不进入飞书表、飞书工作流和仓库。
- [x] Inbox、Agent Jobs、Agent Devices 可读写。
- [x] 云文档可创建、追加和读取。
- [x] 根目录不残留临时日志、JSONL、截图和一次性脚本。
- [x] 自动化测试、编译检查和工作区卫生检查通过。

## 验证结果

- 自动化测试：7 项通过。
- 飞书 CLI 身份：用户身份 ready，token valid。
- 飞书表：`灵感与视频`、`Inbox`、`Agent Jobs`、`Agent Devices` 均可用。
- Local Agent 实际处理 2 条待处理记录，2 条成功，0 条失败。
- OpenCode Go 模型：`deepseek-v4.1-flash`。
- 云文档：已创建、追加并重新读取。

## 风险与遗留

- 多维表格不是事务数据库，Phase 1 多设备领取存在并发竞争残余风险。
- 飞书 CLI 的部分 Windows stdout 中文可能受终端编码影响；批量读取使用 NDJSON。
- 新电脑复用同一飞书应用需要安全分发 App ID / App Secret。
- 视频内容在只有 URL、没有字幕时不能臆测，Phase 2 再接真实抓取与 ASR。
- Phase 1 的租约、心跳、Claim Token、检查点和旧执行者保护尚未实现。

## 证据

- `evidence/phase0-platform-smoke.json`
- `evidence/pull-sync-result.json`
- `evidence/technical-validation.md`
- `evidence/final-verification.txt`
- `evidence/inbox-fields.json`
- `evidence/agent-jobs-fields.json`
- `evidence/agent-devices-fields.json`
- `evidence/doc-fetch-result.json`