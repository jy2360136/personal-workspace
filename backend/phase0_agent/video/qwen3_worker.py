from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser(description="Transcribe one audio slice with Qwen3-ASR")
    parser.add_argument("--audio", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--language", default="Chinese")
    parser.add_argument("--context-file")
    parser.add_argument("--memory-fraction", type=float, default=0.88)
    parser.add_argument("--max-new-tokens", type=int, default=4096)
    args = parser.parse_args()

    audio = Path(args.audio)
    output = Path(args.output)
    model_path = Path(args.model)
    if not audio.is_file() or audio.stat().st_size == 0:
        raise FileNotFoundError(f"audio slice is missing or empty: {audio}")
    if not model_path.is_dir():
        raise FileNotFoundError(f"Qwen3-ASR model directory is missing: {model_path}")

    context = ""
    if args.context_file:
        context_path = Path(args.context_file)
        if context_path.is_file():
            context = context_path.read_text(encoding="utf-8").strip()

    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    os.environ.setdefault("OMP_NUM_THREADS", "4")
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    if os.name != "nt":
        os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")

    try:
        import psutil

        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    except Exception:
        pass

    import torch
    from qwen_asr import Qwen3ASRModel

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is not available for Qwen3-ASR")
    free_bytes, total_bytes = torch.cuda.mem_get_info(0)
    if free_bytes < 3_500 * 1024**2:
        raise RuntimeError(
            "insufficient free GPU memory for Qwen3-ASR; close browsers or GPU-heavy apps and retry"
        )

    torch.cuda.set_per_process_memory_fraction(max(0.5, min(0.98, args.memory_fraction)), 0)
    torch.set_grad_enabled(False)
    torch.cuda.empty_cache()
    torch.cuda.reset_peak_memory_stats()

    load_started = time.perf_counter()
    model = Qwen3ASRModel.from_pretrained(
        str(model_path),
        dtype=torch.bfloat16,
        device_map="cuda:0",
        max_inference_batch_size=1,
        max_new_tokens=max(512, args.max_new_tokens),
    )
    load_seconds = time.perf_counter() - load_started

    started = time.perf_counter()
    results = model.transcribe(
        audio=str(audio),
        context=context,
        language=args.language,
    )
    transcribe_seconds = time.perf_counter() - started
    if not results:
        raise RuntimeError("Qwen3-ASR returned no transcript")
    result = results[0]
    text = str(getattr(result, "text", result) or "").strip()
    if not text:
        raise RuntimeError("Qwen3-ASR returned an empty transcript")

    _write_json(
        output,
        {
            "text": text,
            "language": str(getattr(result, "language", args.language) or args.language),
            "load_seconds": round(load_seconds, 3),
            "transcribe_seconds": round(transcribe_seconds, 3),
            "peak_allocated_gb": round(torch.cuda.max_memory_allocated() / 1024**3, 3),
            "peak_reserved_gb": round(torch.cuda.max_memory_reserved() / 1024**3, 3),
            "gpu_name": torch.cuda.get_device_name(0),
            "gpu_total_gb": round(total_bytes / 1024**3, 3),
            "context_chars": len(context),
        },
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
