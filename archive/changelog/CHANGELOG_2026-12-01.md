# 2026-12-01 开发日志

## Personal AI OS Phase 0 收口

- 阅读完整 PRD，确认第一执行阶段为 Phase 0。
- 修正架构方向：由飞书调用本地 HTTP Bridge 改为 Local Agent 主动拉取飞书。
- 归档早期入站 Bridge 方案及其模板，当前架构不再使用公网回调。
- 重组目录为 `backend/`、`docs/current/`、`docs/work/`、`archive/`、`tests/`、`test-results/`、`logs/`、`scripts/`、`tmp/`、`tools/`。
- 将原始 PRD、旧需求文档和原项目 AGENTS 参考文件移入 `archive/references/`。
- 重写根目录 `AGENTS.md`，删除缠论、股票、nginx 和原项目专属内容。
- 新增拉取式同步器：读取飞书待处理记录，调用 OpenCode Go，回写整理结果、状态和处理时间。
- 新增换电脑 bootstrap 脚本，支持安装依赖、创建虚拟环境、连接飞书 CLI 和生成本地配置。
- 创建 Inbox、Agent Jobs、Agent Devices 最小数据表。
- 验证 Inbox、Agent Jobs、Agent Devices 的创建、读取和更新。
- 验证云文档创建、追加和读取。
- 实际处理两条“灵感与视频”待处理记录，模型调用与回写均成功。
- 新增工作区卫生检查脚本并通过。
- 自动化测试 7 项通过。

## 验证

- `python -m unittest discover -s tests -v`
- `python -m py_compile ...`
- `python start_agent.py connect --check-only`
- `python start_agent.py sync --config config\local.json --dry-run`
- `python scripts/check_workspace_hygiene.py`

## 遗留

- Phase 1 的租约、心跳、Claim Token、跨设备恢复尚未实现。
- 视频、字幕和 ASR 尚未实现。
- 飞书多维表格并发领取残余风险仍需专项测试。
## Phase 1 + Phase 2 实现

- 实现 Agent Device UUID 注册与心跳。
- 实现 Agent Jobs 轮询、Claim Token、租约和写后读取验证。
- 实现阶段检查点、跨设备恢复、重试和执行权失效保护。
- 实现 Bilibili WBI/dm.view 平台字幕与 YouTube manual/automatic captions。
- 实现 yt-dlp 元数据探测、bestaudio 下载和 FFmpeg MP3 提取。
- 实现 OpenAI-compatible ASR、Mock ASR 和 Local Whisper 适配器。
- 实现长音频切片、转写合并和长字幕分块分析。
- 实现章节、总结、核心论点、知识点、研究问题和标签输出。
- 实现字幕/分析云文档、Sources、Notes、Questions、Agent Jobs 回写。
- 建立 Sources、Notes、Questions 飞书表。
- 实测双设备租约接管，旧设备写入被 Claim Token 拒绝。
- 实测 YouTube 6 段字幕、Bilibili 613 段字幕和 Mock ASR 无字幕分支。
- 自动化测试扩展到 22 项并通过。

## Qwen3-ASR 本地转写与重叠切片

- 默认 ASR 切换为本地 Qwen3-ASR-1.7B，独立环境与独立 worker 进程运行。
- 长音频改为低能量点切片，目标 180 秒、最大 240 秒、重叠 2 秒、context 120 字。
- 增加模糊边界去重，避免重叠音频导致文本前缀重复。
- 实测硬切会让句子缺失；5 秒音频重叠可恢复完整句子，context 不能替代重叠。
- 新增 `scripts/setup-qwen3-asr.ps1`，换电脑 bootstrap 可自动准备本地 ASR。
- 自动化测试扩展到 28 项并通过。

## 飞书机器人与可配置 ASR

- ASR 默认目标切片 180 秒、最大 240 秒，所有切片和显存参数可通过配置或环境变量覆盖。
- 新增飞书机器人私聊入口，手机发送文字或视频链接即可自动录入。
- 文字写入 Inbox，并可使用本机 OpenCode Go Key 整理。
- Bilibili / YouTube 链接自动创建视频处理 Agent Job。
- 机器人使用 WebSocket 长连接，不需要公网回调。
- 公司低性能笔记本只使用飞书，不运行 Local Agent 或本地 ASR。
- 新增 `docs/current/project-status.md` 作为项目现状第一入口。
- 自动化测试扩展到 37 项并通过。

## 腾讯云飞书机器人常驻部署

- 机器人部署到腾讯云 /opt/personal-ai-os-bot，独立 systemd 服务 active/enabled。
- 飞书 WebSocket 已连接，Bot identity 可直接读写 Base。
- OpenCode Go 在腾讯云调用成功。
- 现有 /opt/jy_chan、Nginx、MariaDB 保持正常。


## 飞书机器人真实端到端验收

- 手机文字灵感经腾讯云机器人和 OpenCode Go 整理后写入 Inbox。
- 手机 B 站链接自动创建视频任务，家里电脑完成下载、本地 Qwen3-ASR、分析和飞书写回。
- Job `bot-3a94b6c92ea4` completed，Progress 100。
- 修复云端 tmp 权限、失败消息去重、Windows ASR 子进程 UTF-8 和音频检查点复用。
- 无时间戳 ASR 的分析文档不再显示虚假 `[00:00 - 00:00]`。
- 自动化测试扩展到 37 项并通过。

## 多维表格清理与真实视频实跑

- 清理 Phase 0/1/2 模拟、验证、旧原型和上一轮端到端测试数据。
- 保留真实手机文字灵感和新版 B 站视频任务。
- 新视频无平台字幕，本地 Qwen3-ASR 转写 9 分 26 秒音频。
- Job `bot-a528bb08e9bc` completed / 100%，Notes 6 条、Questions 5 条。
- 修复云端 tmp 权限、失败消息去重、Windows UTF-8、音频复用、OpenCode 长输出、空响应重试和心跳终态覆盖。
- 新增 `docs/current/prd-gap-analysis.md`，明确 Phase 3～5 未完成项。
- 自动化测试扩展到 38 项并通过。

## Phase 3～5 MVP

- 新增 Thoughts、Topics、Evidence、Drafts、Knowledge Links、Reviews 表。
- 扩展 Inbox、Sources、Notes、Questions 关联和复习字段。
- 新增 KnowledgeService、SQLite FTS5 索引和 Web Research Adapter。
- 新增 ResearchExecutor、CreationExecutor、ReviewExecutor。
- 新增研究、创作、周报、月报、知识缺口、主题建议、主题关系、观点演变、学习路径 CLI 和 Bot 指令。
- 新增间隔复习 1/3/7/14/30/60/120/240 天。
- 新增幂等飞书表和视图初始化脚本 `scripts/setup-phase3-phase5.py`。
- 修复 Agent 设备名未从配置读取的问题。
- 修复知识索引漏取业务 ID 导致空索引的问题。
- 修复 Research Question 状态枚举和 Topic Evidence 聚合。
- 修复 Phase 5 新指令被 SimulationExecutor 误路由的问题。
- 真实运行 Research、Creation、Weekly、Monthly、Gaps、Topics。
- 真实重建 35 条知识索引记录。
- 腾讯云机器人重新部署，`personal-ai-os-bot` active，WebSocket connected。
- `jy-chan-backend` active，`/api/health` 返回 `{"status":"ok"}`。
- 自动化测试扩展到 51 项并通过。
- 工作区卫生检查通过。

## 项目文档与学习 Harness 路线

- 新增产品目的文档，明确项目不是聊天机器人，而是个人学习 Harness。
- 新增完整信息流文档，说明灵感、视频、文章如何进入 Topic、研究、创作和复盘。
- 新增项目进度口径和剩余任务路线图。
- 新增“13 张物理表收敛为 5 个用户工作台”的优化任务和设计草案。
- 明确当前文章 URL 不会自动抓正文，视频完成后的 Topic 归类仍需优化。

## 空表清理与数据流审计

- 删除飞书 Base 中已确认无记录的旧原型表“灵感与视频”。
- 审计 Thought、Topic、Evidence、Draft、Note、Question、Source 的真实数据来源。
- 确认视频知识点和研究问题由模型结构化输出后由确定性代码落表。
- 确认 Note/Question 当前缺少 Source ID 关联，Job ID 仅承担处理幂等和追溯。
- 确认需要将 Job ID 从用户界面隐藏，并建立 Source -> Note/Question 的正式关系。

## 视频学习档案与 Source 关联修复

- 视频字幕和分析合并为一份“学习档案”云文档。
- 现有 5 个视频 Source 已迁移并生成单一学习档案链接。
- Notes 和 Questions 正式关联 Source ID。
- Source 自动回写 Note IDs 和 Question IDs。
- Job ID 从 Sources、Notes、Questions 用户视图隐藏。
- Questions 增加来源类型：视频、文章、主题推演、手工。
- 31 条 Notes 全部回填 Source ID。
- 21 条视频派生 Questions 回填 Source ID，10 条主题推演 Questions 正确标记来源。
- 自动化测试扩展到 52 项并通过。

## 三个学习工作台初版

- 创建 `01 收集箱` Dashboard：输入总量、待执行任务、失败任务和工作流说明。
- 创建 `02 主题深入` Dashboard：活跃主题、开放问题、研究证据、主题状态分布。
- 创建 `03 创作发布` Dashboard：稿件、复盘、证据、稿件状态分布。
- Topics 新增“活跃主题”视图，默认排除已完成和归档主题。
- 新增 `scripts/setup-learning-workbenches.py`，可幂等重建三个 Dashboard。

## 飞书看板参考调研与 UI 修正

- 调研飞书官方“简洁版-个人任务看板”“学习进度甘特图”“2025个人成长复盘”“读书笔记”“新媒体播客内容创作管理”。
- 确认 Kanban 卡片应以人类可读标题、标签、状态、摘要和日期为主，不应暴露技术 ID。
- 新增 `收集看板`、`主题深入看板`、`研究问题看板`、`创作发布看板`。
- 精简卡片字段，主题卡片增加“下一步”。
- 记录当前主字段为技术 ID 的 UI 技术债。
- 飞书“生成页面”受企业认证/付费版本限制，当前继续深挖原生增强视图。
