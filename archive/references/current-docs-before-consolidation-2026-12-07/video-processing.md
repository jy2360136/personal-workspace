# 视频处理模块

## 目标

把 Bilibili/YouTube 视频链接转换为可回写飞书和用于后续知识沉淀的纯净文稿、章节、总结、知识点和待研究问题。

## 技术路线

```text
yt-dlp probe
  -> 平台字幕
  -> 无字幕：下载音频 -> FFmpeg 提取
  -> Qwen3-ASR 本地转写
  -> 低能量点切片 + 音频重叠 + 上一块 context + 文本去重
  -> Transcript
  -> Model Adapter 分块分析
  -> 云文档 + 飞书表
```

## 平台字幕

Bilibili 参考 `lycohana/bilisum` 的实现：

1. `x/player/wbi/v2` 获取 UP 主字幕。
2. `x/v2/dm/view` 获取 AI 字幕。
3. 优先非 AI 中文，其次 AI 中文，再其他中文，最后任意字幕。
4. 校验 HTTPS 和 `bilibili.com / hdslb.com / bilivideo.com` 域名。
5. 下载 JSON 后转 `{start, end, text}` segments。

YouTube：

- 先读人工字幕，再读自动字幕。
- 优先中文，再英文。
- 优先 `json3`，其次 VTT。
- 解析失败才进入音频 ASR。

平台字幕存在时优先使用，不重复下载音频。

## 无字幕音频与 Qwen3-ASR

默认 Provider：`local-qwen3`。

```text
Local Agent
  -> Qwen3LocalASRAdapter
  -> FFmpeg 按低能量切点切片
  -> 每块启动独立 Qwen3 worker 进程
  -> 返回纯文本
  -> 模糊边界去重
  -> Transcript(text, segments, source=local_qwen3_asr)
```

默认参数：

- 目标块长：180 秒。
- 最大块长：240 秒。
- 切点目标点前后搜索 8 秒，选择最低能量位置。
- 相邻块重叠 2 秒。
- 下一块携带上一块末尾 120 字 context。
- 不加载 ForcedAligner，不生成可靠时间戳。
- 每块使用新进程，避免 CUDA 显存碎片。

为什么同时需要重叠和 context：

- 硬切会让一句完整的话只剩后半段，任何文本 context 都无法恢复缺失音频。
- 音频重叠保证完整句子出现在后一块中。
- context 帮助模型延续话题、用词和语气，但不能代替重叠。
- 模糊去重负责删除重叠区域产生的重复前缀。

详细实验数据见 `docs/current/asr-options.md`。

## 云端回退

保留 OpenAI-compatible `/audio/transcriptions`：

- Provider：`openai-compatible`
- 密钥：`ASR_API_KEY` 或 `SILICONFLOW_ASR_API_KEY`
- 配置：`video.asr_base_url`、`video.asr_model`、`video.asr_chunk_seconds`

本地 GPU 不可用或连续 OOM 时可切换云端回退。

## 分析

转写文本继续转换为带估算时间范围的 segments，供现有分析器使用。短文本直接分析；长文本按字符数分块，再合并为：

- 一句话总结
- 内容概要
- 章节
- 核心论点
- 知识点
- 待研究问题
- 标签

章节时间只能来自平台字幕、转写结果或明确估算，不允许模型凭空编造。

## 产物

```text
data/jobs/<job_id>/input/metadata.json
data/jobs/<job_id>/audio/audio.mp3
data/jobs/<job_id>/transcript/transcript.json
data/jobs/<job_id>/transcript/transcript.md
data/jobs/<job_id>/output/analysis.json
data/jobs/<job_id>/output/analysis.md
data/jobs/<job_id>/output/writeback.json
```

分析和完整字幕合并为一份“学习档案”云文档，URL 写入 Checkpoint，保证跨设备恢复不依赖原设备本地文件。旧版字幕文档和分析文档作为遗留数据保留，但用户视图隐藏。

## 参考项目

- https://github.com/lycohana/bilisum
- 核心参考：`packages/core/src/video_sum_core/pipeline/real.py`
- Bilibili 字幕实现：`apps/service/src/video_sum_service/integrations.py`

只复刻媒体和转写的核心思想，不复制其桌面端、业务后端和知识库实现。

