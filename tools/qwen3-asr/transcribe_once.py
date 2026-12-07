from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Qwen3-ASR once on a local audio file")
    parser.add_argument("audio")
    parser.add_argument("--model", default=r"D:\personal-workspace\data\models\Qwen3-ASR-1.7B")
    parser.add_argument("--language", default="Chinese")
    parser.add_argument("--max-new-tokens", type=int, default=4096)
    parser.add_argument("--memory-fraction", type=float, default=0.82)
    parser.add_argument("--context", default="")
    parser.add_argument("--context-file")
    parser.add_argument("--output")
    args = parser.parse_args()

    audio = Path(args.audio)
    if not audio.exists():
        raise FileNotFoundError(audio)
    context = args.context
    if args.context_file:
        context = Path(args.context_file).read_text(encoding="utf-8")

    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    os.environ.setdefault("OMP_NUM_THREADS", "4")
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")

    try:
        import psutil
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    except Exception:
        pass

    import torch
    from qwen_asr import Qwen3ASRModel

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is not available")
    torch.cuda.set_per_process_memory_fraction(args.memory_fraction, 0)
    torch.set_grad_enabled(False)
    torch.cuda.empty_cache()
    torch.cuda.reset_peak_memory_stats()

    print("CUDA:", torch.cuda.get_device_name(0), flush=True)
    print("Audio:", audio, f"{audio.stat().st_size / 1024 / 1024:.2f} MB", flush=True)
    print("Memory fraction:", args.memory_fraction, flush=True)
    print("Context chars:", len(context), flush=True)

    load_started = time.perf_counter()
    model = Qwen3ASRModel.from_pretrained(
        args.model,
        dtype=torch.bfloat16,
        device_map="cuda:0",
        max_inference_batch_size=1,
        max_new_tokens=args.max_new_tokens,
    )
    load_seconds = time.perf_counter() - load_started
    print(f"Model loaded in {load_seconds:.2f}s", flush=True)
    print("Allocated GB:", round(torch.cuda.memory_allocated() / 1024**3, 3), flush=True)

    started = time.perf_counter()
    results = model.transcribe(audio=str(audio), context=context, language=args.language)
    elapsed = time.perf_counter() - started
    peak_gb = torch.cuda.max_memory_allocated() / 1024**3
    reserved_gb = torch.cuda.max_memory_reserved() / 1024**3

    print("=" * 60)
    for result in results:
        print("Language:", getattr(result, "language", None))
        print("Text:", getattr(result, "text", result))
    print("=" * 60)
    print(f"Transcribe seconds: {elapsed:.2f}")
    print(f"Peak allocated GB: {peak_gb:.3f}")
    print(f"Peak reserved GB: {reserved_gb:.3f}")

    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(
            json.dumps(
                {
                    "text": results[0].text,
                    "language": results[0].language,
                    "elapsed_seconds": round(elapsed, 3),
                    "peak_allocated_gb": round(peak_gb, 3),
                    "peak_reserved_gb": round(reserved_gb, 3),
                    "context_used": context,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        print("Saved:", output, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())