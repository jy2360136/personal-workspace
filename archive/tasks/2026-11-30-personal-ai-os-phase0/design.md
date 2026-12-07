# 设计：拉取式 Local Agent

## 核心决策

飞书是云端数据底座与工作台；Local Agent 主动读取飞书、领取任务、调用模型并回写。飞书不主动访问本地电脑，因此不需要公网入口、内网穿透或常驻 HTTP Bridge。

## 真实调用链

```text
用户在手机/电脑写入飞书
  -> Inbox / Agent Jobs 出现待处理数据
  -> Local Agent 轮询飞书 CLI
  -> 领取任务并写 claimed
  -> 下载资源、获取字幕/ASR（Phase 2）
  -> Model Adapter 调用 OpenCode Go
  -> 结果写入飞书云文档和多维表格
  -> 更新任务状态、检查点、错误和完成时间
```

## Phase 0 范围

- 飞书 CLI 连接和授权。
- 多维表格、字段、记录的基础读写。
- Inbox、Agent Jobs、Agent Devices 最小结构。
- 拉取式文本整理原型。
- OpenCode Go Model Adapter。
- 换电脑后的固定安装与连接流程。

## 数据边界

- 大段字幕、章节和报告放云文档。
- 多维表格保存状态、索引、摘要和链接。
- 本地只保存缓存、临时文件和日志。
- 任务检查点必须可跨设备读取。

## 并发边界

多维表格不具备可靠原子锁。Phase 1 采用领取令牌、重新读取验证和幂等回写降低风险，但必须通过并发测试记录残余竞争窗口。

## 前置知识

- **轮询（Polling）**：Agent 定时问飞书“有没有待处理任务”，而不是飞书通知 Agent。
- **租约（Lease）**：任务在一段时间内归某设备执行；超时后才能被其他设备重新领取。
- **检查点（Checkpoint）**：把已完成阶段和产物位置写入云端，换设备后可继续，而不是从头执行。
- **幂等（Idempotency）**：同一任务重复执行时，不重复创建同一结果或产生重复副作用。

## 目录规范

- `docs/current/` 只保留当前事实。
- `docs/work/tasks/<date-topic>/` 保存当前任务的 task/design/plan。
- `archive/references/` 保存原始需求与外部资料。
- `archive/tasks/` 保存已完成任务和长期证据。
- `backend/` 存放 Local Agent 代码。
- `tests/`、`test-results/`、`logs/`、`tmp/`、`scripts/`、`tools/` 各司其职。

## 结果

Phase 0 不依赖飞书原生 AI。飞书原生 AI 仅作为可选轻量能力；核心 AI 处理由 Local Agent 主动调用 OpenCode Go 完成。