# Qwen3-ASR 本地转写

- 更新日期：2026-12-01
- 本机 GPU：NVIDIA GeForce RTX 4060 Ti 8GB
- 模型：`Qwen/Qwen3-ASR-1.7B`
- 许可证：Apache-2.0
- 当前默认 Provider：`local-qwen3`
- 不加载 ForcedAligner，因为当前只保存纯净文稿，不需要时间戳

## 当前结论

本机可以稳定运行 Qwen3-ASR-1.7B，识别质量明显优于当前实测的 Whisper 方案。默认采用本地模型，不购买云 ASR；云端 OpenAI-compatible ASR 保留为回退路线。

真正影响边界质量的不是 `context`，而是音频是否被硬切：

```text
静音 / 最低能量点切分
  -> 1～3 秒音频重叠
  -> 下一块携带上一块末尾 100～150 字 context
  -> 模糊文本去重
```

`context` 只能帮助模型延续话题、用词和标点，不能恢复输入音频中已经不存在的字。

## 实测环境

- Python 3.11.9 独立环境：`data/envs/qwen3-asr`
- PyTorch 2.11.0+cu128
- qwen-asr 0.0.6
- transformers 4.57.6
- 模型大小：约 4.38GiB
- 每个切片启动新 worker 进程，避免单进程连续推理造成显存碎片

## 性能与显存

| 音频长度 | 转写耗时 | 峰值 allocated | 峰值 reserved | 结果 |
|---:|---:|---:|---:|---|
| 30 秒 | 7.17 秒 | 4.376GB | 4.441GB | 成功 |
| 120 秒 | 23.25 秒 | 4.676GB | 4.727GB | 成功 |
| 300 秒，关闭浏览器 | 101.71 秒 | 6.579GB | 6.838GB | 成功 |
| 300 秒 + 100 字 context | 104.32 秒 | 6.659GB | 6.879GB | 成功 |
| 300 秒 + 150 字 context | 103.95 秒 | 6.782GB | 6.967GB | 成功 |
| 300 秒 + 200 字 context | - | - | - | OOM |

浏览器关闭前后：

- 关闭前 GPU 已用约 1.9GB。
- 关闭 Chrome 后 GPU 已用约 1.0GB。
- 5 分钟切片只有在浏览器等 GPU 占用程序关闭时才适合测试；日常不建议作为默认块长。

## 300 秒边界对照

参考文本是 Bilibili 平台字幕。平台字幕本身并非完美标准答案，因此 CER 只用于相对比较。

| 方案 | CER | 300 秒处文本现象 |
|---|---:|---|
| 硬切 300～600 秒，无 context | 0.18640 | 从“的颜色”半句话开始 |
| 硬切 300～600 秒，100 字 context | 0.18033 | 仍从“颜色”附近开始，缺字无法恢复 |
| 295～600 秒音频重叠 5 秒，无 context | 0.17967 | 完整恢复“那你个人喜欢的穿搭是哪一种……” |
| 重叠 5 秒 + 150 字 context | 0.17790 | 整句完整，整体 CER 最低 |

关键结论：

- 音频重叠解决了硬切造成的句子残片。
- context 把整块 CER 从 17.967% 小幅降到 17.790%，但没有解决边界缺字。
- 因此生产链路必须优先保证切点落在低能量处，并保留少量音频重叠。

## 正式参数

| 参数 | 默认值 | 说明 |
|---|---:|---|
| 目标块长 | 180 秒 | 速度、显存和稳定性平衡 |
| 最大块长 | 240 秒 | 8GB 显存下的常规上限 |
| 切点搜索 | 目标点前后 8 秒 | 选择最低能量位置 |
| 音频重叠 | 2 秒 | 防止一句话跨切点丢失 |
| context | 120 字 | 降低 OOM 风险，保留话题连续性 |
| 独立 Worker | 每块一个进程 | 避免 CUDA 显存碎片 |
| 显存比例 | 0.88 | 浏览器等程序关闭时使用 |
| `max_new_tokens` | 4096 | 长块输出余量 |
| 时间戳 | 不生成 | 当前只保留纯净文稿 |

## 实现位置

- Adapter：`backend/phase0_agent/video/asr.py`
- 独立 Worker：`backend/phase0_agent/video/qwen3_worker.py`
- 安装脚本：`scripts/setup-qwen3-asr.ps1`
- 配置模板：`config/example.json`
- 环境变量：`.env.example`

## 安装与验证

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup-qwen3-asr.ps1
.\.venv\Scripts\personal-ai-os.exe doctor
```

环境或模型放在非默认路径时，在 `.env` 中配置：

```env
ASR_PROVIDER=local-qwen3
QWEN3_ASR_PYTHON=D:\personal-workspace\data\envs\qwen3-asr\Scripts\python.exe
QWEN3_ASR_MODEL=D:\personal-workspace\data\models\Qwen3-ASR-1.7B
```

## 已知限制

- 目前主要验证了一个真实中文视频和少量 5 分钟窗口，仍需更多口音、噪声、BGM、多人对话样本。
- 平台字幕只适合作为相对参考，不等于人工逐字校对真值。
- 5 分钟长块接近 8GB 显存上限；OOM 时系统会优先缩短切片，不建议继续增加 context。
- Qwen3-ASR 不提供可靠时间戳；需要章节时间时仍需 ForcedAligner 或其他对齐方案。

## 可配置切片

默认值针对 8GB 显存设置在 3～4 分钟区间。配置优先级：

```text
环境变量 > config/local.json > 代码默认值
```

`.env` 示例：

```env
ASR_TARGET_CHUNK_SECONDS=180
ASR_MAX_CHUNK_SECONDS=240
ASR_OVERLAP_SECONDS=2
ASR_CONTEXT_CHARS=120
ASR_ENERGY_SCAN_SECONDS=8
ASR_MEMORY_FRACTION=0.88
ASR_MAX_NEW_TOKENS=4096
```

`config/local.json` 示例：

```json
{
  "asr_target_chunk_seconds": 180,
  "asr_max_chunk_seconds": 240,
  "asr_overlap_seconds": 2.0,
  "asr_context_chars": 120,
  "asr_energy_scan_seconds": 8.0,
  "asr_memory_fraction": 0.88,
  "asr_max_new_tokens": 4096
}
```

未来升级到更大显存的显卡后，可以只调整配置，例如：

```env
ASR_TARGET_CHUNK_SECONDS=300
ASR_MAX_CHUNK_SECONDS=360
ASR_MEMORY_FRACTION=0.92
```

不需要修改 Adapter 或 Worker 代码。修改后建议先用 5～10 分钟真实音频做一次显存和 CER 回归。
