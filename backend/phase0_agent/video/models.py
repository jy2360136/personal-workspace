from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class TranscriptSegment:
    start: float
    end: float
    text: str

    def to_dict(self) -> dict[str, Any]:
        return {"start": self.start, "end": self.end, "text": self.text}


@dataclass(frozen=True)
class Transcript:
    text: str
    segments: list[TranscriptSegment]
    source: str
    language: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "segments": [segment.to_dict() for segment in self.segments],
            "source": self.source,
            "language": self.language,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)

    def to_markdown(self, title: str | None = None) -> str:
        lines = []
        if title:
            lines.extend([f"# {title}", ""])
        lines.extend(["## 转写文本", ""])
        if self.source == "local_qwen3_asr":
            lines.append(self.text.strip())
        else:
            for segment in self.segments:
                lines.append(f"[{format_timestamp(segment.start)}] {segment.text}")
        return "\n".join(lines).strip() + "\n"


@dataclass(frozen=True)
class VideoMetadata:
    url: str
    video_id: str
    title: str
    platform: str
    uploader: str = ""
    duration: float = 0.0
    webpage_url: str = ""
    thumbnail: str = ""
    description: str = ""
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class VideoAnalysis:
    one_sentence_summary: str
    overview: str
    chapters: list[dict[str, Any]]
    key_points: list[dict[str, Any]]
    knowledge_points: list[dict[str, Any]]
    research_questions: list[dict[str, Any]]
    tags: list[str]
    raw: dict[str, Any] = field(default_factory=dict)


def format_timestamp(value: float) -> str:
    total = max(0, int(value))
    hours, remainder = divmod(total, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"