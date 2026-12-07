from __future__ import annotations

import glob
import os
import shutil
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from .models import VideoMetadata

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Referer": "https://www.bilibili.com/",
}


def detect_platform(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    if "bilibili.com" in host or host == "b23.tv":
        return "bilibili"
    if "youtube.com" in host or host == "youtu.be":
        return "youtube"
    return "other"


def ffmpeg_executable() -> str:
    configured = os.environ.get("FFMPEG_BINARY", "").strip()
    if configured and Path(configured).exists():
        return configured
    try:
        import imageio_ffmpeg

        candidate = imageio_ffmpeg.get_ffmpeg_exe()
        if candidate and Path(candidate).exists():
            return candidate
    except Exception:
        pass
    candidate = shutil.which("ffmpeg")
    if candidate:
        return candidate
    raise RuntimeError("FFmpeg is not available. Install ffmpeg or imageio-ffmpeg.")


class YtDlpMediaService:
    def __init__(self, *, cookies_file: str | None = None) -> None:
        self._cookies_file = cookies_file
        self._http = httpx.Client(
            timeout=httpx.Timeout(30.0, read=120.0),
            follow_redirects=True,
            headers=BROWSER_HEADERS,
        )

    def close(self) -> None:
        self._http.close()

    def probe(self, url: str) -> VideoMetadata:
        YoutubeDL, DownloadError = self._classes()
        try:
            with YoutubeDL(self._options(skip_download=True)) as ydl:
                info = ydl.extract_info(url, download=False)
        except DownloadError as exc:
            raise RuntimeError(self._friendly_download_error(exc)) from exc
        if not isinstance(info, dict):
            raise RuntimeError("yt-dlp did not return video metadata")
        platform = detect_platform(url)
        return VideoMetadata(
            url=url,
            video_id=str(info.get("id") or ""),
            title=str(info.get("title") or "未命名视频"),
            platform=platform,
            uploader=str(info.get("uploader") or info.get("channel") or ""),
            duration=float(info.get("duration") or 0.0),
            webpage_url=str(info.get("webpage_url") or url),
            thumbnail=str(info.get("thumbnail") or ""),
            description=str(info.get("description") or ""),
            raw=info,
        )

    def download_audio(self, url: str, output_dir: Path) -> Path:
        output_dir.mkdir(parents=True, exist_ok=True)
        output_template = str(output_dir / "audio.%(ext)s")
        options = {
            **self._options(skip_download=False),
            "format": "bestaudio/best",
            "outtmpl": output_template,
            "noplaylist": True,
            "ffmpeg_location": ffmpeg_executable(),
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }
            ],
        }
        YoutubeDL, DownloadError = self._classes()
        try:
            with YoutubeDL(options) as ydl:
                ydl.download([url])
        except DownloadError as exc:
            raise RuntimeError(self._friendly_download_error(exc)) from exc
        candidates = sorted(output_dir.glob("audio.*"))
        audio_files = [path for path in candidates if path.suffix.lower() in {".mp3", ".m4a", ".webm", ".opus", ".wav"}]
        if not audio_files:
            raise RuntimeError("audio download completed without an output file")
        return audio_files[0]

    def download_text(self, url: str) -> str:
        response = self._http.get(url, headers=BROWSER_HEADERS)
        response.raise_for_status()
        return response.text

    def download_json(self, url: str) -> dict[str, Any]:
        response = self._http.get(url, headers=BROWSER_HEADERS)
        response.raise_for_status()
        value = response.json()
        if not isinstance(value, dict):
            raise RuntimeError("platform subtitle response is not a JSON object")
        return value

    def request_json(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        cookie: str | None = None,
    ) -> dict[str, Any]:
        headers = dict(BROWSER_HEADERS)
        if cookie:
            headers["Cookie"] = cookie
        response = self._http.get(url, params=params, headers=headers)
        response.raise_for_status()
        value = response.json()
        if not isinstance(value, dict):
            raise RuntimeError("platform API response is not a JSON object")
        return value

    def _options(self, *, skip_download: bool) -> dict[str, Any]:
        options: dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "http_headers": BROWSER_HEADERS,
            "retries": 3,
            "extractor_retries": 3,
            "fragment_retries": 3,
            "socket_timeout": 30,
            "noplaylist": True,
        }
        if skip_download:
            options["skip_download"] = True
        if self._cookies_file and Path(self._cookies_file).exists():
            options["cookiefile"] = self._cookies_file
        return options

    @staticmethod
    def _classes() -> tuple[Any, Any]:
        from yt_dlp import YoutubeDL
        from yt_dlp.utils import DownloadError

        return YoutubeDL, DownloadError

    @staticmethod
    def _friendly_download_error(error: Exception) -> str:
        message = str(error)
        if "HTTP Error 412" in message:
            return "Bilibili blocked the request with HTTP 412; configure a valid yt-dlp cookies file."
        if "Sign in to confirm" in message or "bot" in message.lower():
            return "The platform requires login or bot verification; configure a cookies file."
        return f"Failed to read or download video with yt-dlp: {message}"