# Qwen3-ASR 重叠切片实测

## 环境

- GPU：NVIDIA GeForce RTX 4060 Ti 8GB
- Python：3.11.9 独立环境
- PyTorch：2.11.0+cu128
- qwen-asr：0.0.6
- transformers：4.57.6
- 模型：`Qwen/Qwen3-ASR-1.7B`
- 未加载 ForcedAligner
- 测试期间关闭 Chrome，GPU 基线占用约 1.0GB

## 300 秒硬切与重叠对照

| 方案 | CER | 边界表现 |
|---|---:|---|
| 300～600 秒硬切，无 context | 0.18640 | 从“的颜色”半句话开始 |
| 300～600 秒硬切，100 字 context | 0.18033 | 仍缺字，context 无法恢复 |
| 295～600 秒，5 秒音频重叠，无 context | 0.17967 | 完整恢复边界句子 |
| 295～600 秒，5 秒音频重叠，150 字 context | 0.17790 | 完整且整体 CER 最低 |

结论：音频重叠是解决硬切断句的关键；context 只能小幅改善整体识别，不能替代重叠。

## 资源

- 300 秒无 context：101.71 秒，peak allocated 6.579GB，peak reserved 6.838GB
- 300 秒 + 100 字 context：104.32 秒，peak allocated 6.659GB，peak reserved 6.879GB
- 300 秒 + 150 字 context：103.95 秒，peak allocated 6.782GB，peak reserved 6.967GB
- 300 秒 + 200 字 context：OOM

## 生产 Adapter 实测

- 输入：300 秒真实 Bilibili 中文音频
- 自动切点：145.8 秒，位于目标点前后最低能量位置
- 切片：0～145.8 秒、143.8～300 秒
- 重叠：2 秒
- 输出：1,886 字纯净文稿
- 结果：成功，未重复边界前缀

## 自动化测试

- 28 项单元测试通过
- 新增测试覆盖低能量切点、切片上限、重叠、模糊去重、Adapter worker 调度
