from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
import tempfile
from array import array
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Callable, Protocol

import httpx

from ..config import VideoSettings
from .media import ffmpeg_executable
from .models import Transcript, TranscriptSegment


class ASRError(RuntimeError):
    def __init__(self, message: str, *, retryable: bool = True) -> None:
        super().__init__(message)
        self.retryable = retryable


class ASRAdapter(Protocol):
    def transcribe(self, audio_path: Path, *, duration: float | None = None, language: str | None = None) -> Transcript: ...


class MockASRAdapter:
    def __init__(self, text: str = "这是模拟转写文本。") -> None:
        self._text = text

    def transcribe(self, audio_path: Path, *, duration: float | None = None, language: str | None = None) -> Transcript:
        del audio_path, language
        total = max(1.0, float(duration or 3.0))
        return Transcript(
            text=self._text,
            segments=_fallback_segments(self._text, total),
            source="mock_asr",
            language="zh",
        )


class OpenAICompatibleASRAdapter:
    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str,
        chunk_seconds: int = 1800,
        timeout_seconds: int = 600,
        http_client: httpx.Client | None = None,
    ) -> None:
        if not api_key:
            raise ASRError("ASR API key is not configured", retryable=False)
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._api_key = api_key
        self._chunk_seconds = max(30, chunk_seconds)
        self._client = http_client or httpx.Client(timeout=httpx.Timeout(60.0, read=timeout_seconds))
        self._owns_client = http_client is None

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def transcribe(self, audio_path: Path, *, duration: float | None = None, language: str | None = None) -> Transcript:
        actual_duration = float(duration or 0.0)
        if actual_duration <= self._chunk_seconds:
            text = self._transcribe_file(audio_path)
            segments = _fallback_segments(text, actual_duration or max(1.0, len(text) / 5))
            return Transcript(text=text, segments=segments, source="asr", language=language)

        with tempfile.TemporaryDirectory(prefix="personal-ai-os-asr-") as temporary:
            chunk_paths = _split_audio(audio_path, Path(temporary), self._chunk_seconds)
            all_segments: list[TranscriptSegment] = []
            for index, chunk in enumerate(chunk_paths):
                text = self._transcribe_file(chunk)
                offset = float(index * self._chunk_seconds)
                chunk_duration = min(float(self._chunk_seconds), max(1.0, actual_duration - offset))
                for segment in _fallback_segments(text, chunk_duration):
                    all_segments.append(
                        TranscriptSegment(
                            start=segment.start + offset,
                            end=segment.end + offset,
                            text=segment.text,
                        )
                    )
            full_text = "\n".join(segment.text for segment in all_segments)
            return Transcript(text=full_text, segments=all_segments, source="asr", language=language)

    def _transcribe_file(self, audio_path: Path) -> str:
        if not audio_path.exists() or audio_path.stat().st_size == 0:
            raise ASRError(f"audio file is missing or empty: {audio_path}", retryable=False)
        url = self._base_url + "/audio/transcriptions"
        headers = {"Authorization": f"Bearer {self._api_key}"}
        with audio_path.open("rb") as stream:
            response = self._client.post(
                url,
                headers=headers,
                data={"model": self._model, "response_format": "json"},
                files={"file": (audio_path.name, stream, _audio_mime(audio_path))},
            )
        if response.status_code in {401, 403}:
            raise ASRError(f"ASR authentication failed: {response.text[:500]}", retryable=False)
        if response.status_code >= 400:
            raise ASRError(f"ASR request failed HTTP {response.status_code}: {response.text[:500]}")
        try:
            payload = response.json()
        except ValueError as exc:
            raise ASRError("ASR returned non-JSON response") from exc
        text = str(payload.get("text") or "").strip() if isinstance(payload, dict) else ""
        if not text:
            raise ASRError("ASR returned empty transcript")
        return text
@dataclass(frozen=True)
class AudioSlice:
    start: float
    end: float
    overlap_seconds: float = 0.0


def _normalize_qwen_language(value: str | None) -> str:
    language = str(value or "Chinese").strip()
    aliases = {
        "zh": "Chinese",
        "zh-cn": "Chinese",
        "zh-hans": "Chinese",
        "zh-hant": "Chinese",
        "chinese": "Chinese",
        "en": "English",
        "en-us": "English",
        "en-gb": "English",
    }
    return aliases.get(language.lower(), language)


class Qwen3LocalASRAdapter:
    """Run Qwen3-ASR in a fresh worker process for every audio slice."""

    def __init__(
        self,
        *,
        python_executable: str,
        model_path: str,
        worker_script: str,
        target_chunk_seconds: int = 180,
        max_chunk_seconds: int = 240,
        overlap_seconds: float = 2.0,
        context_chars: int = 120,
        energy_scan_seconds: float = 8.0,
        memory_fraction: float = 0.88,
        max_new_tokens: int = 4096,
        worker_timeout_seconds: int = 1800,
        energy_finder: Callable[[Path, float, float], float] | None = None,
        worker_runner: Callable[[Path, Path, str, float], dict] | None = None,
    ) -> None:
        self._python = Path(python_executable)
        self._model = Path(model_path)
        self._worker = Path(worker_script)
        self._target_chunk_seconds = max(30, target_chunk_seconds)
        self._max_chunk_seconds = max(self._target_chunk_seconds, max_chunk_seconds)
        self._overlap_seconds = max(0.0, overlap_seconds)
        self._context_chars = max(0, context_chars)
        self._energy_scan_seconds = max(0.0, energy_scan_seconds)
        self._memory_fraction = max(0.5, min(0.98, memory_fraction))
        self._max_new_tokens = max(512, max_new_tokens)
        self._worker_timeout_seconds = max(300, worker_timeout_seconds)
        self._energy_finder = energy_finder or find_low_energy_cut
        self._worker_runner = worker_runner

    def transcribe(
        self,
        audio_path: Path,
        *,
        duration: float | None = None,
        language: str | None = None,
    ) -> Transcript:
        if not audio_path.is_file() or audio_path.stat().st_size == 0:
            raise ASRError(f"audio file is missing or empty: {audio_path}", retryable=False)
        self._validate_paths()
        actual_duration = float(duration or 0.0)
        if actual_duration <= 0:
            actual_duration = probe_audio_duration(audio_path)

        def find_cut(center: float) -> float:
            return self._energy_finder(audio_path, center, self._energy_scan_seconds)

        slices = plan_audio_slices(
            actual_duration,
            target_chunk_seconds=self._target_chunk_seconds,
            max_chunk_seconds=self._max_chunk_seconds,
            overlap_seconds=self._overlap_seconds,
            energy_finder=find_cut if self._energy_scan_seconds > 0 else None,
        )

        all_text: list[str] = []
        segments: list[TranscriptSegment] = []
        worker_language = _normalize_qwen_language(language)
        detected_language = worker_language
        work_root = audio_path.parent / ".asr-slices"
        work_root.mkdir(parents=True, exist_ok=True)

        with tempfile.TemporaryDirectory(prefix="qwen3-asr-", dir=str(work_root)) as temporary:
            temporary_path = Path(temporary)
            for index, audio_slice in enumerate(slices):
                context = "".join(all_text)[-self._context_chars :] if self._context_chars else ""
                if len(slices) == 1:
                    slice_path = audio_path
                else:
                    slice_path = temporary_path / f"slice-{index:03d}.mp3"
                    extract_audio_slice(audio_path, slice_path, audio_slice.start, audio_slice.end)
                result = self._run_worker(
                    slice_path,
                    temporary_path,
                    context,
                    audio_slice.end - audio_slice.start,
                    language=worker_language,
                )
                raw_text = str(result.get("text") or "").strip()
                if not raw_text:
                    raise ASRError(f"Qwen3-ASR returned an empty transcript for slice {index}")
                detected_language = str(result.get("language") or detected_language)
                new_text = join_overlap_text(context, raw_text) if index and audio_slice.overlap_seconds > 0 else raw_text
                if not new_text.strip():
                    continue
                all_text.append(new_text.strip())
                slice_duration = max(0.1, audio_slice.end - audio_slice.start)
                for segment in _fallback_segments(new_text, slice_duration):
                    segments.append(
                        TranscriptSegment(
                            start=audio_slice.start + segment.start,
                            end=min(audio_slice.end, audio_slice.start + segment.end),
                            text=segment.text,
                        )
                    )

        full_text = "\n".join(text for text in all_text if text).strip()
        if not full_text:
            raise ASRError("Qwen3-ASR returned no usable transcript")
        return Transcript(
            text=full_text,
            segments=segments,
            source="local_qwen3_asr",
            language=detected_language,
        )

    def _validate_paths(self) -> None:
        if not self._python.is_file():
            raise ASRError(f"Qwen3-ASR Python environment is missing: {self._python}", retryable=False)
        if not self._worker.is_file():
            raise ASRError(f"Qwen3-ASR worker script is missing: {self._worker}", retryable=False)
        if not self._model.is_dir():
            raise ASRError(f"Qwen3-ASR model directory is missing: {self._model}", retryable=False)

    def _run_worker(
        self,
        audio_path: Path,
        temporary_path: Path,
        context: str,
        slice_duration: float,
        *,
        language: str,
    ) -> dict:
        if self._worker_runner is not None:
            return self._worker_runner(audio_path, temporary_path, context, slice_duration)
        context_path = temporary_path / "context.txt"
        context_path.write_text(context, encoding="utf-8")
        output_path = temporary_path / f"worker-{audio_path.stem}.json"
        command = [
            str(self._python),
            str(self._worker),
            "--audio",
            str(audio_path),
            "--output",
            str(output_path),
            "--model",
            str(self._model),
            "--language",
            language,
            "--context-file",
            str(context_path),
            "--memory-fraction",
            str(self._memory_fraction),
            "--max-new-tokens",
            str(self._max_new_tokens),
        ]
        timeout = max(self._worker_timeout_seconds, int(slice_duration * 4 + 300))
        completed = subprocess.run(
            command,
            cwd=str(Path(__file__).resolve().parents[3]),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env={**os.environ, "PYTHONUTF8": "1"},
        )
        if completed.returncode != 0 or not output_path.is_file():
            details = (completed.stderr or completed.stdout or "").strip()[-1600:]
            raise ASRError(f"Qwen3-ASR worker failed: {details or 'unknown worker error'}")
        try:
            payload = json.loads(output_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ASRError("Qwen3-ASR worker returned invalid JSON") from exc
        if not isinstance(payload, dict):
            raise ASRError("Qwen3-ASR worker returned an invalid payload")
        return payload


def create_asr_adapter(settings: VideoSettings) -> ASRAdapter:
    provider = settings.asr_provider.strip().lower()
    if provider in {"mock", "static"}:
        return MockASRAdapter()
    if provider in {"local-qwen3", "qwen3", "qwen3-asr"}:
        return Qwen3LocalASRAdapter(
            python_executable=settings.qwen3_asr_python,
            model_path=settings.qwen3_asr_model_path,
            worker_script=settings.qwen3_asr_worker_script,
            target_chunk_seconds=settings.asr_target_chunk_seconds,
            max_chunk_seconds=settings.asr_max_chunk_seconds,
            overlap_seconds=settings.asr_overlap_seconds,
            context_chars=settings.asr_context_chars,
            energy_scan_seconds=settings.asr_energy_scan_seconds,
            memory_fraction=settings.asr_memory_fraction,
            max_new_tokens=settings.asr_max_new_tokens,
            worker_timeout_seconds=settings.asr_timeout_seconds,
        )
    if provider in {"local-whisper", "whisper", "local"}:
        return LocalWhisperASRAdapter(
            model=os.environ.get("WHISPER_MODEL", "small"),
            device=os.environ.get("WHISPER_DEVICE", "cpu"),
            compute_type=os.environ.get("WHISPER_COMPUTE_TYPE", "int8"),
        )
    api_key = os.environ.get("ASR_API_KEY") or os.environ.get("SILICONFLOW_ASR_API_KEY") or ""
    return OpenAICompatibleASRAdapter(
        base_url=settings.asr_base_url,
        model=settings.asr_model,
        api_key=api_key,
        chunk_seconds=settings.asr_chunk_seconds,
        timeout_seconds=settings.asr_timeout_seconds,
    )


def probe_audio_duration(audio_path: Path) -> float:
    ffmpeg = ffmpeg_executable()
    completed = subprocess.run(
        [ffmpeg, "-hide_banner", "-i", str(audio_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", completed.stderr or "")
    if not match:
        raise ASRError(f"Could not determine audio duration: {audio_path}")
    hours, minutes, seconds = match.groups()
    duration = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    if duration <= 0:
        raise ASRError(f"Audio duration is not positive: {audio_path}")
    return duration


def find_low_energy_cut(
    audio_path: Path,
    center_seconds: float,
    scan_seconds: float = 8.0,
    *,
    sample_rate: int = 16000,
    frame_seconds: float = 0.1,
) -> float:
    radius = max(0.5, scan_seconds)
    start = max(0.0, center_seconds - radius)
    window = radius * 2
    completed = subprocess.run(
        [
            ffmpeg_executable(),
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            f"{start:.3f}",
            "-t",
            f"{window:.3f}",
            "-i",
            str(audio_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(sample_rate),
            "-f",
            "f32le",
            "pipe:1",
        ],
        capture_output=True,
        timeout=90,
    )
    if completed.returncode != 0 or not completed.stdout:
        return center_seconds
    samples = array("f")
    samples.frombytes(completed.stdout)
    if sys.byteorder != "little":
        samples.byteswap()
    frame_size = max(1, int(sample_rate * frame_seconds))
    if len(samples) < frame_size:
        return center_seconds

    scores: list[float] = []
    frame_centers: list[float] = []
    for offset in range(0, len(samples) - frame_size + 1, frame_size):
        frame = samples[offset : offset + frame_size]
        mean = sum(frame) / len(frame)
        variance = sum((sample - mean) ** 2 for sample in frame) / len(frame)
        scores.append(variance)
        frame_centers.append(start + (offset + frame_size / 2) / sample_rate)
    if not scores:
        return center_seconds

    smoothed = [
        sum(scores[max(0, index - 1) : min(len(scores), index + 2)])
        / len(scores[max(0, index - 1) : min(len(scores), index + 2)])
        for index in range(len(scores))
    ]
    ordered = sorted(smoothed)
    floor = ordered[0]
    median = ordered[len(ordered) // 2]
    threshold = floor + 0.12 * max(0.0, median - floor)
    groups: list[list[int]] = []
    current: list[int] = []
    for index, score in enumerate(smoothed):
        if score <= threshold:
            current.append(index)
        elif current:
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    if not groups:
        return frame_centers[min(range(len(smoothed)), key=smoothed.__getitem__)]

    def group_rank(group: list[int]) -> tuple[int, float]:
        midpoint = (frame_centers[group[0]] + frame_centers[group[-1]]) / 2
        return len(group), -abs(midpoint - center_seconds)

    best = max(groups, key=group_rank)
    cut = (frame_centers[best[0]] + frame_centers[best[-1]]) / 2
    return round(min(center_seconds + radius, max(center_seconds - radius, cut)), 3)


def plan_audio_slices(
    duration: float,
    *,
    target_chunk_seconds: int = 180,
    max_chunk_seconds: int = 240,
    overlap_seconds: float = 2.0,
    energy_finder: Callable[[float], float] | None = None,
) -> list[AudioSlice]:
    duration = max(0.1, float(duration))
    target = max(30, target_chunk_seconds)
    maximum = max(target, max_chunk_seconds)
    overlap = max(0.0, min(overlap_seconds, target / 2))
    if duration <= maximum:
        return [AudioSlice(0.0, duration, 0.0)]

    chunks_by_target = math.ceil(duration / target)
    chunks_by_maximum = math.ceil((duration - overlap) / max(1.0, maximum - overlap))
    chunk_count = max(2, chunks_by_target, chunks_by_maximum)
    centers = [duration * index / chunk_count for index in range(1, chunk_count)]
    cuts: list[float] = []
    minimum_gap = min(60.0, target * 0.4)
    for center in centers:
        lower = (cuts[-1] + minimum_gap) if cuts else minimum_gap
        upper = duration - minimum_gap
        candidate = float(energy_finder(center)) if energy_finder else center
        candidate = min(upper, max(lower, candidate))
        if not cuts or candidate - cuts[-1] >= minimum_gap:
            cuts.append(round(candidate, 3))

    slices: list[AudioSlice] = []
    for index, cut in enumerate(cuts):
        start = 0.0 if index == 0 else max(0.0, cuts[index - 1] - overlap)
        slices.append(AudioSlice(round(start, 3), round(cut, 3), 0.0 if index == 0 else overlap))
    if cuts:
        slices.append(AudioSlice(round(max(0.0, cuts[-1] - overlap), 3), round(duration, 3), overlap))
    return slices or [AudioSlice(0.0, duration, 0.0)]


def extract_audio_slice(audio_path: Path, output_path: Path, start: float, end: float) -> Path:
    completed = subprocess.run(
        [
            ffmpeg_executable(),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-ss",
            f"{start:.3f}",
            "-i",
            str(audio_path),
            "-t",
            f"{max(0.1, end - start):.3f}",
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-b:a",
            "64k",
            str(output_path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,
    )
    if completed.returncode != 0 or not output_path.is_file():
        raise ASRError(f"FFmpeg slice extraction failed: {(completed.stderr or '')[-1000:]}")
    return output_path


_PUNCTUATION = set(' \t\r\n，。！？、；：,.!?;:"\'“”‘’（）()[]{}<>《》-—_…·')


def _normalized_text_with_offsets(text: str) -> tuple[str, list[int]]:
    characters: list[str] = []
    offsets: list[int] = []
    for index, character in enumerate(text):
        if character in _PUNCTUATION or character.isspace():
            continue
        characters.append(character.lower())
        offsets.append(index)
    return "".join(characters), offsets


def join_overlap_text(
    previous_text: str,
    current_text: str,
    *,
    max_chars: int = 320,
    min_match_chars: int = 12,
    min_block_chars: int = 4,
    max_gap_chars: int = 6,
    end_slack_chars: int = 6,
) -> str:
    """Remove duplicated audio-overlap prefix using fuzzy suffix/prefix alignment."""
    current_text = current_text.strip()
    if not previous_text.strip() or not current_text:
        return current_text
    previous_normalized, _ = _normalized_text_with_offsets(previous_text)
    current_normalized, current_offsets = _normalized_text_with_offsets(current_text)
    if not previous_normalized or not current_normalized:
        return current_text

    tail = previous_normalized[-max_chars:]
    tail_offset = len(previous_normalized) - len(tail)
    head = current_normalized[:max_chars]
    all_blocks = [
        block
        for block in SequenceMatcher(None, tail, head, autojunk=False).get_matching_blocks()
        if block.size >= min_block_chars
    ]
    candidates: list[tuple[int, float, list]] = []
    for first in all_blocks:
        if first.b > 12:
            continue
        chain = [first]
        total_match = first.size
        last = first
        for block in all_blocks:
            if block.a <= last.a or block.b <= last.b:
                continue
            if block.a - (last.a + last.size) > max_gap_chars:
                continue
            if block.b - (last.b + last.size) > max_gap_chars:
                continue
            chain.append(block)
            total_match += block.size
            last = block
        previous_end = tail_offset + last.a + last.size
        if abs(previous_end - len(previous_normalized)) > end_slack_chars:
            continue
        previous_span = last.a + last.size - chain[0].a
        current_span = last.b + last.size - chain[0].b
        coverage = total_match / max(1, previous_span, current_span)
        if total_match >= min_match_chars and coverage >= 0.6:
            candidates.append((total_match, coverage, chain))

    if not candidates:
        return current_text
    _, _, chain = max(candidates, key=lambda item: (item[0], item[1]))
    remove_normalized_chars = chain[-1].b + chain[-1].size
    if remove_normalized_chars >= len(current_normalized):
        return ""
    cut_at = current_offsets[remove_normalized_chars - 1] + 1
    remainder = current_text[cut_at:]
    return remainder.lstrip('，。！？、；：,.!?;: \t\r\n')


class LocalWhisperASRAdapter:
    def __init__(self, *, model: str = "small", device: str = "cpu", compute_type: str = "int8") -> None:
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise ASRError("faster-whisper is not installed; install personal-ai-os-agent[local-asr]", retryable=False) from exc
        self._model = WhisperModel(model, device=device, compute_type=compute_type)

    def transcribe(self, audio_path: Path, *, duration: float | None = None, language: str | None = None) -> Transcript:
        del duration
        segments_iterator, info = self._model.transcribe(str(audio_path), language=language, vad_filter=True)
        segments = [
            TranscriptSegment(start=float(item.start), end=float(item.end), text=str(item.text).strip())
            for item in segments_iterator
            if str(item.text).strip()
        ]
        return Transcript(
            text="\n".join(segment.text for segment in segments),
            segments=segments,
            source="local_whisper",
            language=str(getattr(info, "language", language or "")),
        )


def _split_audio(audio_path: Path, output_dir: Path, chunk_seconds: int) -> list[Path]:
    ffmpeg = ffmpeg_executable()
    output_pattern = output_dir / "chunk_%03d.mp3"
    command = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(audio_path),
        "-f",
        "segment",
        "-segment_time",
        str(chunk_seconds),
        "-ac",
        "1",
        "-ar",
        "16000",
        "-b:a",
        "64k",
        str(output_pattern),
    ]
    completed = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    if completed.returncode != 0:
        raise ASRError(f"FFmpeg audio segmentation failed: {completed.stderr[-1000:]}")
    chunks = sorted(output_dir.glob("chunk_*.mp3"))
    if not chunks:
        raise ASRError("FFmpeg did not create audio chunks")
    return chunks


def _fallback_segments(text: str, duration: float) -> list[TranscriptSegment]:
    phrases = [item.strip() for item in re.split(r"(?<=[。！？!?])\s*", text) if item.strip()]
    if not phrases:
        return []
    step = max(0.5, duration / len(phrases))
    return [
        TranscriptSegment(start=index * step, end=(index + 1) * step, text=phrase)
        for index, phrase in enumerate(phrases)
    ]


def _audio_mime(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".wav":
        return "audio/wav"
    if suffix in {".m4a", ".mp4"}:
        return "audio/mp4"
    if suffix == ".ogg":
        return "audio/ogg"
    return "audio/mpeg"