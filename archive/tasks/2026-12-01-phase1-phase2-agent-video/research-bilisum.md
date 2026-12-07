# BiliSum 视频字幕与 ASR 技术调研

## 来源

- 仓库：https://github.com/lycohana/bilisum
- 核心流水线：`packages/core/src/video_sum_core/pipeline/real.py`
- Bilibili/平台集成：`apps/service/src/video_sum_service/integrations.py`
- 转写子进程：`packages/core/src/video_sum_core/transcribe_subprocess.py`
- 配置说明：`docs/configuration.md`

## 总体方案

BiliSum 使用 `yt-dlp + FFmpeg + ASR Adapter + LLM`：

```text
URL
  -> yt-dlp probe metadata
  -> 平台字幕优先
  -> 无字幕则下载 bestaudio
  -> FFmpeg 提取 MP3
  -> ASR（SiliconFlow / Whisper / FunASR / 多模态）
  -> 带时间戳 segments
  -> 分块总结和结构化输出
```

## Bilibili 有字幕

`fetch_bilibili_subtitle` 分两步：

1. 用 `x/player/wbi/v2?bvid=...&cid=...` 取 UP 主字幕列表。
2. 如果没有，再用 `x/v2/dm/view?type=1&oid=<cid>&pid=<aid>` 取 AI 字幕列表。

字幕选择优先级：

1. 非 AI 中文字幕。
2. AI 中文字幕。
3. 任意中文字幕。
4. 第一个可用字幕。

字幕 URL 必须转为 HTTPS，并限制在 `bilibili.com`、`hdslb.com`、`bilivideo.com` 域名内，防止 SSRF。下载 JSON 后将 `from`、`to`、`content` 转为 segments。

## YouTube 有字幕

BiliSum 当前主流程没有显式写 `writesubtitles`，主要是 `yt-dlp` 探测后直接下载音频走 ASR。为降低成本和延迟，我们会在本项目补充：

- 优先读取 `info.subtitles`（人工字幕）。
- 再读取 `info.automatic_captions`（自动字幕）。
- 优先中文，其次英文。
- 优先 `json3`，其次 `vtt`。
- 解析为统一 segments；失败才回退 ASR。

## 无平台字幕

`_download_audio` 使用：

```python
{
  "format": "bestaudio/best",
  "postprocessors": [{
    "key": "FFmpegExtractAudio",
    "preferredcodec": "mp3",
    "preferredquality": "192"
  }],
  "noplaylist": True,
}
```

同时配置 cookie 文件应对 B 站风控，并对 HTTP 412、浏览器 Cookie 解密失败给出专门错误。

## ASR

BiliSum 支持四类：

- SiliconFlow `/audio/transcriptions`，模型 `TeleAI/TeleSpeechASR`。
- OpenAI-compatible 多模态音频接口。
- faster-whisper 本地转写。
- FunASR（QwenASR）。

长音频由 FFmpeg 按时间切片，再并发调用 ASR，最后给每个片段加回时间偏移并合并。FunASR/Whisper 放在子进程里，避免模型加载污染主进程。

## 对本项目的落地结论

1. 采用 `yt-dlp` 统一探测和音频下载。
2. Bilibili 优先平台字幕；YouTube 优先 manual/automatic captions。
3. 无字幕时下载音频并调用 ASR Adapter。
4. ASR 使用 OpenAI-compatible 接口作为默认云方案，保留本地 Whisper 扩展点。
5. 转写文本统一为 `{start, end, text}` segments，便于章节时间戳和断点恢复。
6. 不复制 BiliSum 的 Electron/FastAPI/SQLite 业务层，只复刻媒体与转写关键能力。