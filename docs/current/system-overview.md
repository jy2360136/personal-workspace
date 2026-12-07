# 系统概览

- 更新时间：2026-12-07
- 本文描述当前真实运行架构，不代表生产环境已经部署。

## 总体架构

~~~text
输入层
  飞书机器人 / Vue Web
        ↓
应用层
  FastAPI + SQLAlchemy + Cookie 认证
        ↓
数据层
  开发：SQLite
  生产目标：腾讯云 MariaDB
        ↑
执行层
  家里 Windows Local Agent 主动领取 Job
        ↓
  视频下载 / 平台字幕 / Qwen3-ASR / 文章抽取 / OpenCode Go
~~~

## 设备职责

| 设备 | 职责 |
|---|---|
| 手机 | 飞书机器人快速输入文字、视频链接、文章链接 |
| 腾讯云服务器 | 在线 API、飞书机器人、生产数据库、Web 静态资源；目标环境 |
| 家里高性能 Windows | Local Agent、视频/音频文件、ASR、批量模型调用 |
| 公司低性能笔记本 | 只访问飞书或 Web，不运行 Agent/ASR |

## 当前输入链路

~~~text
手机飞书消息
  -> POST /api/ingest/feishu
  -> raw_messages + sources + jobs

Vue 快速输入
  -> POST /api/quick-input
  -> raw_messages + sources + jobs

同一 URL
  -> 保留所有 RawMessage
  -> 只复用一个 Source
~~~

## Job 执行链路

~~~text
Local Agent
  -> POST /api/agent/jobs/claim
  -> 心跳续租 / Checkpoint
  -> 视频：平台字幕优先，否则音频下载 + Qwen3-ASR
  -> 文章：Trafilatura 正文抽取
  -> 独立章节识别与质量校验
  -> 每章生成 1-3 张聚合知识卡
  -> 精确 evidence quote 修复
  -> POST /api/agent/jobs/{id}/complete
  -> source_sections + ai_notes + anchors
~~~

## 当前模块

| 模块 | 状态 | 职责 |
|---|---|---|
| Vue Web 工作台 | 本地可用 | 收集箱、章节阅读、知识卡审核、主题树 |
| FastAPI | 本地可用 | 认证、Source/Note/Topic/Job/Discussion/Agent API |
| SQLAlchemy 模型 | 本地可用 | RawMessage、Source、Section、AiNote、Topic、Job 等 |
| Alembic | 可用 | 当前 head：`c91d4a7e2b10` |
| Local Agent | 本地可用 | 主动 Claim、心跳、完成/失败回写 |
| 视频/ASR | 本地可用 | Bilibili/YouTube、平台字幕、本地 Qwen3-ASR |
| 文章抽取 | 本地可用 | Trafilatura |
| OpenCode Go Adapter | 本地可用 | 章节、知识卡、讨论和画像生成 |
| 飞书机器人 | 部分迁移 | 手机输入优先写新 API；旧路径仍需清理 |
| 创作发布 | 置灰 | 后续开放 |

## 关键数据模型

### RawMessage / Source

- RawMessage 保存每次原始发送，永久不删。
- Source 是处理层去重对象，保存标题、类型、平台、URL、正文和状态。
- SourceSection 保存视频/文章章节：
  - ordinal
  - title
  - summary
  - start_offset
  - end_offset

### AiNote

- 统一承载 AI 知识卡，不再区分 Note/Question 表。
- 状态：pending / accepted / rejected。
- 保留区分的内部原因、证据依据、版本和讨论。
- 锚点字段：
  - section_id
  - anchor_quote
  - anchor_prefix
  - anchor_suffix
  - anchor_start / anchor_end

### Topic

固定层级：

~~~text
Domain
  └─ Topic
       └─ Subtopic
~~~

第一版 Subtopic 不再嵌套。知识卡可以有一个主 Topic 和多个相关 Topic。

### Job

- Source 类型决定 job_type。
- Claim Token、租约、心跳、Checkpoint、重试次数均持久化。
- `replace_pending=true` 的新结果成功回写后才替换旧待审核知识卡。

## 收集箱交互

### 来源区

- 待处理 / 已处理 / 已废弃。
- 来源卡片两行：标题 + 知识卡状态计数。
- 视频、文章、随想不同图标。
- 来源软废弃只归档，不删除原始消息。

### 阅读区

- 章节默认显示标题和 mini-brief，可展开原文。
- 当前高亮对应知识卡 evidence quote。
- 点击高亮跳到知识卡；知识卡可定位原文并返回。
- 原文/知识卡两个独立滚动区。

### 知识卡

- 类型和标题同行展示。
- 正文完整显示，不出现无展开入口的省略号。
- 操作：定位原文、采纳、废弃、关联主题、继续深入。
- 废弃原因进入学习反馈。

## 生成质量规则

- 内容章节数不设固定上限，由主题变化决定。
- 章节必须覆盖全文并落在完整句子边界。
- 同一实体/主题只生成一张知识卡。
- 短视频目标 3-5 张，长视频最多 6-8 张。
- 结论和疑问合并，进一步追问写在卡内。
- Evidence quote 必须精确匹配原文。
- 同锚点多结果合并。
- 商业推广和互动尾注不进入知识卡。

## 学习反馈闭环

~~~text
用户废弃知识卡 + 原因
  -> learning_feedback
  -> Local Agent 下一次分析注入近期反馈
  -> learning_profiles 版本化学习画像
  -> Prompt 持续收敛
~~~

画像只作为偏好信号，不能自动修改用户正式规则。

## API 约定

- 用户接口：HttpOnly Cookie。
- 飞书/Agent：`x-agent-token`。
- Agent Complete/Fail/Heartbeat：额外携带 `x-claim-token`。
- 用户时间统一 Asia/Shanghai。
- API 入口与清单见 `docs/current/operations.md`。

## 安全边界

- 密钥只放环境变量或本机安全存储。
- 不把 OpenCode Go Key、飞书 Secret、JWT Secret 写入仓库、日志或前端产物。
- 外部 URL、文章、字幕、文件名和模型输出都视为不可信输入。
- 模型不能直接获得任意文件、网络和系统权限；工具边界由 Agent 控制。

## 旧飞书系统边界

旧飞书 Base、旧工作台投影和飞书 CLI 脚本仍保留为历史/迁移参考，但：

- 飞书 Base 不是当前主数据库。
- Web 前端不依赖飞书表完成日常 CRUD。
- 旧飞书执行器不得与新的 Local Agent 同时运行。
