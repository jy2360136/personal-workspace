# 设计：Phase 1 + Phase 2

## Phase 1 调度

飞书 Agent Jobs 是任务来源，Agent Devices 是设备来源。多维表格不具备原子锁，因此采用：

1. 生成随机 Claim Token。
2. 写入 Device ID、Claim Token、租约和 claimed 状态。
3. 重新读取任务并验证所有权。
4. 执行期间定时心跳续租。
5. 每次阶段提交前再次检查 Claim Token。
6. 租约过期任务允许其他设备重新领取。
7. 旧执行者发现 Token 变化后停止写入。

## Phase 2 视频处理

```text
yt-dlp probe
  -> Bilibili：WBI / dm.view 字幕接口
  -> YouTube：manual/automatic captions（json3/vtt）
  -> 有字幕：解析为带时间戳片段
  -> 无字幕：yt-dlp bestaudio + ffmpeg 提取音频
  -> ASR Adapter（OpenAI-compatible 或本地 Whisper）
  -> 分段章节、总结、知识点、问题
  -> 字幕文档 + 分析文档
  -> Sources / Notes / Questions / Agent Jobs 回写
```

## bilisum 参考结论

- 探测和下载统一使用 `yt-dlp`。
- Bilibili 通过 `x/player/wbi/v2` 与 `x/v2/dm/view` 获取 UP 主或 AI 字幕。
- 无字幕时下载 `bestaudio/best`，用 FFmpeg 转 MP3。
- ASR 支持 SiliconFlow、兼容多模态接口、本地 Whisper、FunASR。
- 长音频按时间切片、并发转写，再合并时间戳。
- 字幕和分析文档统一保存为可恢复产物。

我们的实现吸收这些模式，但不复制其 Electron/FastAPI/SQLite 全栈应用。