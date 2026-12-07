from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from .media import YtDlpMediaService
from .models import Transcript, TranscriptSegment, VideoMetadata

ALLOWED_BILIBILI_SUBTITLE_DOMAINS = ("bilibili.com", "hdslb.com", "bilivideo.com")


class PlatformSubtitleService:
    def __init__(self, media: YtDlpMediaService, *, cookies_file: str | None = None) -> None:
        self._media = media
        self._cookies_file = cookies_file

    def fetch(self, metadata: VideoMetadata) -> Transcript | None:
        if metadata.platform == "bilibili":
            return self.fetch_bilibili(metadata)
        if metadata.platform == "youtube":
            return self.fetch_youtube(metadata)
        return None

    def fetch_bilibili(self, metadata: VideoMetadata) -> Transcript | None:
        raw = metadata.raw
        bvid = str(raw.get("id") or "").strip()
        aid = _to_int(raw.get("aid") or raw.get("av_id"))
        cid = _to_int(raw.get("cid")) or _extract_cid(raw)
        cookie = _bilibili_cookie_from_file(self._cookies_file)

        if bvid and (not aid or not cid):
            try:
                view = self._media.request_json(
                    "https://api.bilibili.com/x/web-interface/view",
                    params={"bvid": bvid},
                    cookie=cookie,
                )
                data = view.get("data")
                if isinstance(data, dict):
                    aid = aid or _to_int(data.get("aid"))
                    cid = cid or _to_int(data.get("cid"))
            except Exception:
                pass

        tracks: list[dict[str, Any]] = []
        if bvid and cid:
            try:
                wbi = self._media.request_json(
                    "https://api.bilibili.com/x/player/wbi/v2",
                    params={"bvid": bvid, "cid": cid},
                    cookie=cookie,
                )
                tracks = _subtitle_tracks_from_payload(wbi)
            except Exception:
                tracks = []
        if not tracks and aid and cid:
            try:
                dm = self._media.request_json(
                    "https://api.bilibili.com/x/v2/dm/view",
                    params={"type": 1, "oid": cid, "pid": aid},
                    cookie=cookie,
                )
                tracks = _subtitle_tracks_from_payload(dm)
            except Exception:
                tracks = []
        if not tracks:
            return None

        track = _select_bilibili_track(tracks)
        if not track:
            return None
        subtitle_url = str(track.get("subtitle_url") or "").strip()
        if subtitle_url.startswith("//"):
            subtitle_url = "https:" + subtitle_url
        if subtitle_url.startswith("http://"):
            subtitle_url = "https://" + subtitle_url[len("http://"):]
        parsed = urlparse(subtitle_url)
        if parsed.scheme != "https" or not any(
            parsed.netloc == domain or parsed.netloc.endswith("." + domain)
            for domain in ALLOWED_BILIBILI_SUBTITLE_DOMAINS
        ):
            return None

        payload = self._media.download_json(subtitle_url)
        segments = parse_bilibili_subtitle_payload(payload)
        if not segments:
            return None
        return Transcript(
            text="\n".join(segment.text for segment in segments),
            segments=segments,
            source="bilibili_subtitle",
            language=str(track.get("lan") or track.get("lan_doc") or ""),
        )

    def fetch_youtube(self, metadata: VideoMetadata) -> Transcript | None:
        raw = metadata.raw
        manual = raw.get("subtitles") if isinstance(raw.get("subtitles"), dict) else {}
        automatic = raw.get("automatic_captions") if isinstance(raw.get("automatic_captions"), dict) else {}
        for source_name, tracks_by_language in (("youtube_subtitle", manual), ("youtube_auto_subtitle", automatic)):
            track = _select_youtube_track(tracks_by_language)
            if not track:
                continue
            url, language = track
            try:
                text = self._media.download_text(url)
                segments = parse_youtube_subtitle(text, hint=url)
            except Exception:
                continue
            if segments:
                return Transcript(
                    text="\n".join(segment.text for segment in segments),
                    segments=segments,
                    source=source_name,
                    language=language,
                )
        return None


def parse_bilibili_subtitle_payload(payload: dict[str, Any]) -> list[TranscriptSegment]:
    body: Any = None
    candidates = [payload.get("body")]
    for key in ("data", "result", "subtitle"):
        nested = payload.get(key)
        if isinstance(nested, dict):
            candidates.append(nested.get("body"))
    for candidate in candidates:
        if isinstance(candidate, list):
            body = candidate
            break
    if not isinstance(body, list):
        return []
    segments: list[TranscriptSegment] = []
    for item in body:
        if not isinstance(item, dict):
            continue
        text = str(item.get("content") or "").strip()
        if not text:
            continue
        segments.append(
            TranscriptSegment(
                start=float(item.get("from") or 0.0),
                end=float(item.get("to") or 0.0),
                text=text,
            )
        )
    return segments


def parse_youtube_subtitle(text: str, *, hint: str = "") -> list[TranscriptSegment]:
    stripped = text.lstrip()
    if stripped.startswith("{") or "json3" in hint.lower():
        return _parse_json3(stripped)
    if "WEBVTT" in stripped[:200].upper() or "-->" in stripped:
        return _parse_vtt(stripped)
    return []


def _parse_json3(text: str) -> list[TranscriptSegment]:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return []
    events = payload.get("events") if isinstance(payload, dict) else None
    if not isinstance(events, list):
        return []
    segments: list[TranscriptSegment] = []
    for event in events:
        if not isinstance(event, dict):
            continue
        parts = event.get("segs")
        if not isinstance(parts, list):
            continue
        line = "".join(str(part.get("utf8") or "") for part in parts if isinstance(part, dict)).strip()
        if not line or line == "\n":
            continue
        start = float(event.get("tStartMs") or 0) / 1000.0
        duration = float(event.get("dDurationMs") or 0) / 1000.0
        segments.append(TranscriptSegment(start=start, end=start + duration, text=line))
    return _dedupe_segments(segments)


def _parse_vtt(text: str) -> list[TranscriptSegment]:
    lines = text.replace("\r\n", "\n").split("\n")
    segments: list[TranscriptSegment] = []
    index = 0
    time_re = re.compile(r"(?P<start>\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?)\s*-->\s*(?P<end>\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?)")
    while index < len(lines):
        match = time_re.search(lines[index])
        if not match:
            index += 1
            continue
        start = _parse_time(match.group("start"))
        end = _parse_time(match.group("end"))
        index += 1
        content: list[str] = []
        while index < len(lines) and lines[index].strip():
            cleaned = re.sub(r"<[^>]+>", "", lines[index]).strip()
            if cleaned:
                content.append(cleaned)
            index += 1
        text_value = " ".join(content).strip()
        if text_value:
            segments.append(TranscriptSegment(start=start, end=end, text=text_value))
    return _dedupe_segments(segments)


def _dedupe_segments(segments: list[TranscriptSegment]) -> list[TranscriptSegment]:
    result: list[TranscriptSegment] = []
    previous = ""
    for segment in segments:
        normalized = re.sub(r"\s+", " ", segment.text).strip()
        if not normalized or normalized == previous:
            continue
        result.append(TranscriptSegment(segment.start, segment.end, normalized))
        previous = normalized
    return result


def _parse_time(value: str) -> float:
    parts = value.split(":")
    if len(parts) == 2:
        minutes, seconds = parts
        return int(minutes) * 60 + float(seconds)
    hours, minutes, seconds = parts
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def _subtitle_tracks_from_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    data = payload.get("data")
    if not isinstance(data, dict):
        return []
    subtitle = data.get("subtitle")
    if not isinstance(subtitle, dict):
        return []
    tracks = subtitle.get("subtitles")
    return [item for item in tracks if isinstance(item, dict)] if isinstance(tracks, list) else []


def _select_bilibili_track(tracks: list[dict[str, Any]]) -> dict[str, Any] | None:
    priorities = [
        lambda item: "ai-" not in str(item.get("lan") or "").lower() and ("中文" in str(item.get("lan_doc") or "") or "zh" in str(item.get("lan") or "").lower()),
        lambda item: str(item.get("lan") or "").lower().startswith("ai-zh") or ("中文" in str(item.get("lan_doc") or "") and "ai-" in str(item.get("lan") or "")),
        lambda item: "中文" in str(item.get("lan_doc") or "") or "zh" in str(item.get("lan") or "").lower(),
        lambda item: bool(item.get("subtitle_url")),
    ]
    for predicate in priorities:
        for item in tracks:
            if predicate(item):
                return item
    return None


def _select_youtube_track(tracks_by_language: Any) -> tuple[str, str] | None:
    if not isinstance(tracks_by_language, dict):
        return None
    preferred = ["zh-Hans", "zh-CN", "zh", "zh-Hant", "en", "en-US", "en-GB"]
    language_keys = [key for key in preferred if key in tracks_by_language]
    language_keys.extend(key for key in tracks_by_language if key not in language_keys)
    extension_priority = {"json3": 0, "vtt": 1, "srt": 2}
    for language in language_keys:
        tracks = tracks_by_language.get(language)
        if not isinstance(tracks, list):
            continue
        ordered = sorted(
            (item for item in tracks if isinstance(item, dict) and item.get("url")),
            key=lambda item: extension_priority.get(str(item.get("ext") or "").lower(), 9),
        )
        for track in ordered:
            return str(track["url"]), language
    return None


def _extract_cid(raw: dict[str, Any]) -> int | None:
    formats = raw.get("formats")
    if isinstance(formats, list):
        for fmt in formats:
            if not isinstance(fmt, dict):
                continue
            value = parse_qs(urlparse(str(fmt.get("url") or "")).query).get("cid")
            if value:
                return _to_int(value[0])
    return None


def _bilibili_cookie_from_file(path: str | None) -> str | None:
    if not path:
        return None
    cookie_path = Path(path)
    if not cookie_path.exists():
        return None
    parts = []
    for line in cookie_path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        columns = line.split("\t")
        if len(columns) >= 7 and "bilibili.com" in columns[0]:
            parts.append(f"{columns[5]}={columns[6]}")
    return "; ".join(parts) or None


def _to_int(value: Any) -> int | None:
    try:
        return int(value) if value is not None and str(value).strip() else None
    except (TypeError, ValueError):
        return None