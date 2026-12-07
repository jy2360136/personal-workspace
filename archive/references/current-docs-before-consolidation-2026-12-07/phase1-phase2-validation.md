# Phase 1 + Phase 2 验证结论

- 验证日期：2026-12-01
- 飞书 Base：https://my.feishu.cn/base/ZyxhbEhssarM15soWPXcUyAFnBh

## Phase 1

### 已验证

- `home-pc` 与 `office-pc` 分别生成独立 Device UUID 并注册。
- 模拟任务按 `probe -> transcribe -> summarize` 阶段执行并完成。
- `sim-phase1-two-device-001` 使用过期租约交给 `office-pc`。
- 新设备读取已有 `probe` 检查点并继续，未重复执行 `probe`。
- 任务最终 `completed`，Progress 100。
- `office-pc` 的 Device ID 成为最终执行者，Claim Count 为 2。
- 旧 `home-pc` Claim Token 尝试心跳时被拒绝，输出 `execution ownership lost`。

### 关键限制

飞书多维表格没有 CAS/事务锁。写后重新读取能降低双领取风险，但不能证明零竞争。并发领取仍需专项压力测试。

## Phase 2

### YouTube 有字幕

- 测试视频：`https://www.youtube.com/watch?v=jNQXAC9IVRw`
- 标题：`Me at the zoo`
- 字幕来源：人工字幕
- 解析结果：6 个带时间戳 segments
- 任务：`video-phase2-001`
- 结果：完成，Notes 2 条，Questions 2 条

输出文档：

- 字幕：https://my.feishu.cn/docx/G3SqdTJIFoshA9xyt5AcRYUHnBd
- 分析：https://my.feishu.cn/docx/Fqu8dLFXIoxj8NxV6uIcgJRynhb

### Bilibili 有字幕

- 测试视频：`https://www.bilibili.com/video/BV1Ci1Az5EsP`
- 字幕来源：Bilibili 平台字幕
- 解析结果：613 个 segments
- 保存成功。

### 无字幕音频与 ASR 分支

- 平台无字幕时使用 yt-dlp `bestaudio/best` + FFmpeg 提取 MP3。
- 默认 ASR：本地 Qwen3-ASR-1.7B，独立 worker 进程。
- 已用真实中文音频验证 30 秒、120 秒、300 秒和 300 秒上下文场景。
- 300 秒生产 Adapter 验证：自动选择 145.8 秒低能量切点，两块重叠 2 秒并完成去重，输出 1,886 字纯净文稿。
- 5 分钟切片峰值 reserved 约 6.84～6.97GB；仅在关闭 Chrome 后稳定通过。
- 硬切边界会造成半句话缺失；5 秒音频重叠可恢复完整句子，150 字 context 仅带来小幅整体 CER 改善。
- 云端 OpenAI-compatible ASR 保留为回退，真实云 Key 尚未验收。

### 结构化分析

已生成并验证：

- 一句话总结
- 内容概要
- 章节与时间范围
- 核心论点
- 知识点
- 待研究问题
- 标签

### 飞书回写

已验证：

- 字幕云文档
- 分析云文档
- Sources
- Notes
- Questions
- Agent Jobs Result Document、Status、Progress、Checkpoint

## 与 BiliSum 的差异

- 复刻其 `yt-dlp + 平台字幕 + FFmpeg + ASR` 核心路线。
- 补充 YouTube 自带字幕优先解析，而不是全部直接走音频 ASR。
- 不复制 Electron 桌面端、FastAPI 业务层和 SQLite 知识库。
- 将任务调度、检查点和多设备恢复建立在飞书数据表上。

### 阶段云文档检查点

- 任务：`video-phase2-checkpoint-doc-001`
- 字幕与分析文档在进入后续阶段前即写入飞书。
- Checkpoint 保存 `transcript_document` 和 `analysis_document` URL。
- 跨设备恢复时可复用云端文档，而不依赖原设备本地文件。
- 分析文档：https://my.feishu.cn/docx/CvEudCZPyoTgQzxlkrscSNwrnwe

### 自动化测试

- 38 项单元测试通过。
- 覆盖 Claim Token、租约恢复、旧执行者保护、取消、Bilibili/YouTube 字幕、Qwen3-ASR 低能量切片、重叠去重、结构化分析和视频流水线。


## 飞书机器人与可配置 ASR

### ASR 切片

- 默认目标 180 秒、最大 240 秒，处于 3～4 分钟安全区间。
- 目标/最大切片、重叠、context、切点搜索、显存比例和最大输出 token 均可配置。
- 配置优先级：环境变量 > `config/local.json` > 代码默认值。
- 已增加配置解析测试，未来升级显卡无需修改代码。

### 飞书机器人

- Bot identity：ready。
- `im.message.receive_v1` 事件预检：ready。
- 机器人已成功发送私聊消息并建立 p2p chat。
- 文字消息自动写入 Inbox，并可调用 OpenCode Go 整理。
- Bilibili / YouTube 链接自动创建 Inbox 和 Agent Jobs 视频任务。
- 已实现发送者白名单、仅私聊、message_id 去重和机器人自动回复。
- 真实手机文字消息与 B 站视频链接均已验收通过。
- 最新真实视频 `bot-a528bb08e9bc`：9 分 26 秒，无平台字幕，本地 Qwen3-ASR 转写，Job completed / 100%。
- 最新字幕文档：https://my.feishu.cn/docx/VABrdTlmvoV1Hrx4dBwc1HNAnHc
- 最新分析文档：https://my.feishu.cn/docx/T9JXdwPV0oJU8nx7EwxcUMIJnMe
- 最新任务创建 Notes 6 条、Questions 5 条。

### 设备边界

- 家里高性能电脑是唯一长期 Local Agent。
- 公司低性能笔记本只使用飞书，不安装 Local Agent 或本地 ASR。

## Phase 3～5 真实链路验证

- 研究 Job `phase-58adb811c466`：completed / 100%。
  - Topic：`topic-47acbe913f95`
  - Evidence：2 条
  - 报告：https://my.feishu.cn/docx/C3YudZLP7oBxnlxXhWgckNIQnEf
- 创作 Job `phase-f20e7d1f079e`：completed / 100%。
  - Draft：`draft-840d0262ec37`
  - 初稿：https://my.feishu.cn/docx/RaTOdounio3yfaxS8necwQ8ynse
- 周报 Job `phase-122e80e1fa55`：completed / 100%。
  - 报告：https://my.feishu.cn/docx/WDxNdEPq0osuWrxZjVYcu42enTb
- 月报 Job `phase-629d225669c1`：completed / 100%。
  - 报告：https://my.feishu.cn/docx/MUsddAZBLohiTBxxoW0cDPvhnzd
- 知识缺口 Job `phase-416987beb3e8`：completed / 100%。
  - 报告：https://my.feishu.cn/docx/HbApddgb3oWoxJx51Hgc6qXNnkc
- 主题建议 Job `phase-9838eb1b9ca2`：completed / 100%。
  - 报告：https://my.feishu.cn/docx/D2OGdCoVaoSnwGx4BDYcXuK6neg
- 主题关系、观点演变、学习路径 Job 已完成并生成云文档。
- 关键词索引真实重建：126 条内容。
- 自动化测试扩展到 55 项并通过。
- 工作区卫生检查通过。
- 腾讯云 `personal-ai-os-bot` active，WebSocket connected。
- 原有 `jy-chan-backend` active，`/api/health` 返回 `{"status":"ok"}`。


