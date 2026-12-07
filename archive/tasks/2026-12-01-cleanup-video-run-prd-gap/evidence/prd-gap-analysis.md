# PRD 完成度与差距分析

- 对照文档：`archive/references/Personal_AI_OS_PRD_V1.md`（文件内版本 V2.2）
- 更新时间：2026-12-01
- 结论：Phase 0、Phase 1、Phase 2 的核心闭环已完成；Phase 3 只完成自动生成 Notes/Questions 的部分能力；Phase 4、Phase 5 尚未开始。

## 状态说明

- ✅ 已完成并经过真实运行或自动化测试
- ⚠️ 部分完成或与 PRD 有偏差
- ❌ 尚未实现

## Phase 0～2

| PRD 需求 | 状态 | 当前情况 |
|---|---:|---|
| 飞书多维表格与云文档读写 | ✅ | 已验证 |
| Local Agent 主动轮询和领取任务 | ✅ | 已实现 |
| Device UUID 注册 | ✅ | 已实现 |
| Claim Token、心跳、租约 | ✅ | 已实现 |
| 检查点与跨设备恢复 | ⚠️ | 逻辑已实测；实际主要设备只有家里电脑，公司笔记本按用户决定不运行 Agent |
| retry_pending、failed、取消 | ✅ | 已实现 |
| Bilibili / YouTube 平台字幕 | ✅ | 自动字幕优先，平台无字幕时才进入音频下载 |
| 无字幕音频下载和 ASR | ✅ | 本地 Qwen3-ASR-1.7B 已真实跑通 |
| 低能量切片、重叠、context、边界去重 | ✅ | 已实现，参数可配置 |
| 结构化章节、总结、知识点、问题 | ✅ | OpenCode Go 生成并写回 |
| 字幕文档 | ✅ | 飞书云文档 |
| 分析文档 | ✅ | 飞书云文档 |
| Sources / Notes / Questions / Agent Jobs 回写 | ✅ | 已实测 |
| 飞书移动端入口 | ✅ | 腾讯云机器人私聊已实测 |
| 两台真实 Windows 电脑跨设备接管 | ⚠️ | 模拟双设备验证通过；尚未在两台实体电脑上验收 |
| 并发领取压力测试 | ❌ | 尚未专项测试 |
| 文章链接、PDF、本地音视频、网页正文 | ❌ | 当前视频 Pipeline 只处理 Bilibili / YouTube URL |
| 视频截图与 VLM 图文理解 | ❌ | 尚未实现 |
| 本地 ASR 的时间戳 | ⚠️ | 当前按用户要求只保留纯净文稿，不提供可靠时间戳；平台字幕仍保留时间戳 |

## Phase 3：知识管理与选题

| PRD 需求 | 状态 | 当前情况 |
|---|---:|---|
| Notes 管理 | ⚠️ | 视频知识点会自动创建 Notes；尚缺人工编辑、合并和状态管理 |
| Thoughts 管理 | ❌ | 当前用 Inbox 承载灵感，没有独立 Thoughts 表和流程 |
| Questions 管理 | ⚠️ | 视频问题会自动创建；尚缺回答、暂缓、归档和研究结论流程 |
| Topics 管理 | ❌ | 尚未创建 Topics 表 |
| Source / Note / Thought / Question 关联 Topic | ❌ | 尚未实现 |
| Thought 转 Topic | ❌ | 尚未实现 |
| Question / Source 关联 Topic | ❌ | 尚未实现 |
| 用户人工调整关联 | ❌ | 尚未实现 |
| 九类飞书工作台视图 | ⚠️ | 基础表存在，但没有完整九类视图和仪表盘 |
| Topics 汇集资料、笔记、想法和问题 | ❌ | 尚未实现 |

## Phase 4：AI 研究与创作

以下均未完成：

- Research Job。
- 研究计划生成。
- 外部资料搜索与访问。
- Evidence 表和证据记录。
- 研究报告生成。
- Topic/Question 研究流程。
- Drafts 表和稿件管理。
- 大纲生成。
- 文章、口播稿、短视频脚本生成。
- 稿件与 Source / Evidence / Note / Topic 的溯源关联。

## Phase 5：长期学习与迭代

以下均未完成：

- 周报、月报。
- 学习主题进展回顾。
- 知识复习和间隔复习。
- 主题关联建议。
- 知识缺口识别。
- 自动推荐待研究问题。
- 个人观点演变记录。
- 长期知识图谱。
- 语义检索/RAG。
- 学习路径推荐。

## 数据模型差距

当前已存在的表：

- Inbox
- Agent Jobs
- Agent Devices
- Sources
- Notes
- Questions
- 灵感与视频（旧原型表，已清空）

PRD 中尚未创建的表：

- Thoughts
- Topics
- Evidence
- Drafts

现有 Notes / Questions 字段也未覆盖 PRD 的全部关联、状态、结论和更新时间要求。

## 运行与可靠性差距

- 家里 Windows Agent 当前用后台脚本运行，不是 Windows Service 或托盘程序，尚未配置开机自启。
- 腾讯云机器人已经 systemd 开机自启。
- 多设备并发 Claim 的残余竞争窗口仍需压力测试。
- 长视频、强噪声、BGM、多人对话的 ASR 质量样本还不够。
- 云端 OpenCode Go 异常和超时已有重试边界，但还需要长期稳定性监控。
- 当前 Local Agent 单任务串行执行，`max_concurrent_jobs` 尚未真正支持多并发。

## 推荐优先级

### P0：稳定性和可运维性

1. 把家里 Windows Local Agent 注册为开机自启后台服务。
2. 增加并发领取、断网恢复、进程崩溃恢复压力测试。
3. 增加任务、设备、机器人异常告警和统计。
4. 补全飞书工作台核心视图和失败任务处理入口。

### P1：Phase 3 知识与选题

1. 创建 Thoughts、Topics 表。
2. 创建 Source/Note/Thought/Question 与 Topic 的关联。
3. 支持 Thought 转 Topic。
4. 支持 Question 状态、回答和研究结论。
5. 建立 Inbox → Sources/Notes/Thoughts/Questions 的分流。
6. 完成九类飞书视图。

### P2：视频能力增强

1. 文章链接、PDF、网页正文和本地音视频。
2. 视频截图、关键帧和 VLM 图文笔记。
3. 更多真实视频的 ASR 准确率、显存和性能统计。
4. 可选 ForcedAligner；仅在用户明确需要时间戳时启用。

### P3：Phase 4 / Phase 5

1. Research Job、Evidence、研究报告。
2. Drafts、大纲、文章和口播稿。
3. 语义检索、长期复习、周报月报和知识缺口。
