# Qwen3-ASR 本地实验与诊断

正式接入代码在：

- `backend/phase0_agent/video/asr.py`
- `backend/phase0_agent/video/qwen3_worker.py`

## 当前推荐配置

- 目标切片：180 秒。
- 最大切片：240 秒。
- 切点前后搜索 8 秒最低能量点。
- 音频重叠：2 秒。
- context：120 字。
- 每个切片一个独立 worker 进程。
- 不加载 ForcedAligner。

## 实测结论

- 30 秒真实中文音频：约 7.17 秒，峰值显存约 4.44GB。
- 120 秒真实中文音频：约 23.25 秒，峰值显存约 4.73GB。
- 300 秒真实中文音频：约 101.71 秒，峰值显存 reserved 约 6.84GB。
- 300 秒 + 150 字 context：约 103.95 秒，峰值 reserved 约 6.97GB。
- 300 秒 + 200 字 context：OOM。
- 5 分钟长块要求关闭 Chrome 等高 GPU 占用程序。

300 秒硬切对照：

- 无重叠：CER 0.18640，边界从半句话开始。
- 无重叠 + 100 字 context：CER 0.18033，仍无法恢复缺字。
- 重叠 5 秒：CER 0.17967，边界句子完整。
- 重叠 5 秒 + 150 字 context：CER 0.17790，完整性和整体 CER 最好。

结论：优先保证音频重叠，`context` 不能替代重叠。

## 脚本

单次独立 worker：

```powershell
$env:TMP='D:\personal-workspace\data\tmp'
$env:TEMP='D:\personal-workspace\data\tmp'
data\envs\qwen3-asr\Scripts\python.exe `
  backend\phase0_agent\video\qwen3_worker.py `
  --audio data\tmp\sample.mp3 `
  --model data\models\Qwen3-ASR-1.7B `
  --output data\tmp\sample.json
```

`transcribe_once.py` 和 `context_experiment.py` 仅用于历史对照实验；正式接入使用 Adapter。

## 安装

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup-qwen3-asr.ps1
```
