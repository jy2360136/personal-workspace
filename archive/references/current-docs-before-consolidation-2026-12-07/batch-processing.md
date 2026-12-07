# 批量处理工作流

- 更新时间：2026-12-06
- 状态：本地真实批量运行通过
- 入口：scripts/process_personal_ai_os_jobs.py

## 调用链

~~~text
Vue / 飞书原始输入
  -> Source + Job
  -> 本机批处理器通过 Agent API 领取 Job
  -> 视频：平台字幕优先；无字幕则下载音频并调用 Qwen3-ASR
  -> 文章：Trafilatura 抽取正文
  -> 随想：读取原文直接整理
  -> 读取最近废弃反馈与最新学习画像
  -> OpenCode Go 聚合分析并过滤广告噪声
  -> Agent Complete API 回写字幕/正文、摘要和 AI 笔记
~~~

## 运行命令

~~~powershell
.\.venv\Scripts\python.exe scripts\process_personal_ai_os_jobs.py
~~~

单任务试跑：

~~~powershell
.\.venv\Scripts\python.exe scripts\process_personal_ai_os_jobs.py --max-jobs 1
~~~

已有任务不重新入队：

~~~powershell
.\.venv\Scripts\python.exe scripts\process_personal_ai_os_jobs.py --no-enqueue
~~~

## 本地真实运行结果

- 初始批量 Job：12 个，全部 completed。
- 视频：8 个，平台字幕均不可用，全部完成本地 Qwen3-ASR。
- 文章：3 个，正文抽取和模型分析成功。
- 随想：1 个，摘要、观点和问题生成成功。
- 初始批量新增 AI 笔记：148 条。
- 当前 AI 笔记总数：129 条（122 待审核、6 已采纳、1 已废弃）。
- Source：13 个，原始消息 13 条。
- 重复的《AI管理学》无 URL 来源已把原始消息合并到有 URL 的正式来源，原始消息未丢失。
- 新增第 13 个 Job：复用《最被低估的4种补剂》已有字幕重新分析，替换旧待审核笔记。
- 重分析前 13 条碎片结论，重分析后为 4 条聚合结论 + 4 条问题；商业推广卡为 0。
- 新增第 14 个 Job：《女儿上小学了，AI时代，下一代学什么？》从 21 条碎片笔记重分析为 4 张知识卡，独立疑问卡为 0，每张卡包含进一步追问。
- 新增第 15 个 Job：《最被低估的4种补剂》再次按合并规则重分析为 4 张知识卡，独立疑问卡为 0。
- 章节与锚点验证：补剂来源 5 章/7 张锚定知识卡；女儿学习来源 3 章/4 张；AI 管理学文章 6 章/11 张。
- 章节识别与知识卡生成已拆为独立模型步骤；章节调用失败时回退到句群/主题转折词切分。

## 中间产物

- 数据主源：data/personal_ai_os.db（仅本地开发）。
- 视频/音频/字幕/分析缓存：data/jobs/web-<job-id>/。
- 运行报告：test-results/2026-12-05-workflow/batch-report.json。
- 全量汇总：test-results/2026-12-05-workflow/workflow-summary.json。

批处理报告只保留任务、计数、文本长度和来源元信息，不复制字幕全文。

## 生成质量规则

- `knowledge_points` 是视频学习卡唯一主来源，不再同时把 `key_points` 和 `knowledge_points` 重复生成成多张卡。
- 同一实体或概念只保留一张卡，合并定义、方法、证据强度、限制和行动建议。
- 短视频目标 3-5 张知识卡，长视频最多 6-8 张，不为凑数拆条。
- 结论和疑问合并为单一知识卡；进一步追问写入卡片的 open_questions 段落，不再生成独立疑问卡。
- 商业推广、优惠券、小程序、带货、价格促销和购买渠道会被 Prompt 与确定性过滤双重排除。
- 已有字幕的重新分析不会重新下载媒体，也不会覆盖已采纳或已废弃笔记。

## 已修复的问题

- Qwen3-ASR 的语言参数从 zh 统一映射为 Chinese，避免 worker ValueError。
- 失败重试时复用已经下载的音频，不重复下载。
- 补幂等的 Source 重新处理 API，避免重复创建活动 Job。
- 处理报告去除字幕正文，避免把敏感长文本写入测试证据。

## 部署前仍需完成

- 在腾讯云 MariaDB 执行 Alembic 迁移和备份/回滚演练。
- 配置生产 HTTPS、域名、CORS、Cookie 和所有密钥。
- 部署 FastAPI 与 Vue dist 到 systemd/Nginx。
- 把当前批处理 CLI 包装为 Windows 后台服务或托盘入口。
- 飞书机器人切换到生产 API，并完成真实手机消息 smoke test。
- 对历史来源分批使用 `replace_pending` 重新分析，逐步统一到新的实体聚合规则。
