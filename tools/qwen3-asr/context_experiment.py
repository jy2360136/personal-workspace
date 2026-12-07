from __future__ import annotations

import argparse
import json
import os
import re
import time
from pathlib import Path


def normalize_text(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[\s\u3000]+", "", text)
    text = re.sub(r"[，。！？、；：,.!?;:\"'“”‘’（）()\[\]{}<>《》\-—_…·]", "", text)
    return text


def levenshtein(a: str, b: str) -> int:
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(current[-1] + 1, previous[j] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


def cer(reference: str, hypothesis: str) -> float:
    ref = normalize_text(reference)
    hyp = normalize_text(hypothesis)
    if not ref:
        return 0.0 if not hyp else 1.0
    return levenshtein(ref, hyp) / len(ref)


def reference_text(segments: list[dict], start: float, end: float) -> str:
    return "".join(str(item.get("text") or "") for item in segments if start <= float(item.get("start") or 0) < end)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--chunk1", required=True)
    parser.add_argument("--chunk2", required=True)
    parser.add_argument("--reference-json", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--context-chars", type=int, default=200)
    parser.add_argument("--max-new-tokens", type=int, default=4096)
    parser.add_argument("--memory-fraction", type=float, default=0.82)
    args = parser.parse_args()

    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    os.environ.setdefault("OMP_NUM_THREADS", "4")
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

    try:
        import psutil
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    except Exception:
        pass

    import torch
    from qwen_asr import Qwen3ASRModel

    reference = json.loads(Path(args.reference_json).read_text(encoding="utf-8"))
    segments = reference.get("segments", [])
    ref1 = reference_text(segments, 0, 300)
    ref2 = reference_text(segments, 300, 600)
    ref_boundary = ref1[-180:] + ref2[:320]

    torch.cuda.set_per_process_memory_fraction(args.memory_fraction, 0)
    torch.set_grad_enabled(False)
    torch.cuda.empty_cache()

    print("Loading model...", flush=True)
    load_started = time.perf_counter()
    model = Qwen3ASRModel.from_pretrained(
        r"D:\personal-workspace\data\models\Qwen3-ASR-1.7B",
        dtype=torch.bfloat16,
        device_map="cuda:0",
        max_inference_batch_size=1,
        max_new_tokens=args.max_new_tokens,
    )
    load_seconds = time.perf_counter() - load_started
    print(f"Model loaded in {load_seconds:.2f}s", flush=True)

    def run(audio: str, context: str = "") -> dict:
        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats()
        started = time.perf_counter()
        result = model.transcribe(audio=audio, context=context, language="Chinese")[0]
        elapsed = time.perf_counter() - started
        return {
            "text": str(result.text or ""),
            "language": str(result.language or ""),
            "elapsed_seconds": round(elapsed, 3),
            "peak_allocated_gb": round(torch.cuda.max_memory_allocated() / 1024**3, 3),
            "peak_reserved_gb": round(torch.cuda.max_memory_reserved() / 1024**3, 3),
        }

    first = run(args.chunk1)
    second_base = run(args.chunk2)
    context_tail = first["text"][-args.context_chars:]
    second_context = run(args.chunk2, context=context_tail)

    pred_boundary_base = first["text"][-180:] + second_base["text"][:320]
    pred_boundary_context = first["text"][-180:] + second_context["text"][:320]
    payload = {
        "load_seconds": round(load_seconds, 3),
        "context_chars": args.context_chars,
        "context_tail": context_tail,
        "chunk1": first,
        "chunk2_without_context": second_base,
        "chunk2_with_context": second_context,
        "reference": {
            "chunk1_chars": len(ref1),
            "chunk2_chars": len(ref2),
            "boundary": ref_boundary,
            "chunk1_text": ref1,
            "chunk2_text": ref2,
        },
        "metrics": {
            "chunk1_cer": round(cer(ref1, first["text"]), 5),
            "chunk2_without_context_cer": round(cer(ref2, second_base["text"]), 5),
            "chunk2_with_context_cer": round(cer(ref2, second_context["text"]), 5),
            "boundary_without_context_cer": round(cer(ref_boundary, pred_boundary_base), 5),
            "boundary_with_context_cer": round(cer(ref_boundary, pred_boundary_context), 5),
        },
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(payload["metrics"], ensure_ascii=False, indent=2))
    print("Saved:", output, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())