from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from phase0_agent.video.asr import ASRError, OpenAICompatibleASRAdapter  # noqa: E402


class ASRTests(unittest.TestCase):
    def test_openai_compatible_transcription(self) -> None:
        captured = {}
        def handler(request: httpx.Request) -> httpx.Response:
            captured["url"] = str(request.url)
            captured["auth"] = request.headers.get("Authorization")
            captured["body"] = request.content
            return httpx.Response(200, json={"text": "这是转写结果。第二句。"})
        client = httpx.Client(transport=httpx.MockTransport(handler))
        with tempfile.TemporaryDirectory() as temporary:
            audio = Path(temporary) / "audio.mp3"
            audio.write_bytes(b"fake-audio")
            adapter = OpenAICompatibleASRAdapter(base_url="https://example.test/v1", model="test-asr", api_key="secret", http_client=client)
            transcript = adapter.transcribe(audio, duration=4.0)
        self.assertEqual("这是转写结果。第二句。", transcript.text)
        self.assertGreaterEqual(len(transcript.segments), 1)
        self.assertEqual("https://example.test/v1/audio/transcriptions", captured["url"])
        self.assertEqual("Bearer secret", captured["auth"])
        self.assertIn(b"test-asr", captured["body"])

    def test_auth_error_is_non_retryable(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(401, json={"error": "bad key"})
        client = httpx.Client(transport=httpx.MockTransport(handler))
        with tempfile.TemporaryDirectory() as temporary:
            audio = Path(temporary) / "audio.mp3"
            audio.write_bytes(b"fake-audio")
            adapter = OpenAICompatibleASRAdapter(base_url="https://example.test/v1", model="test-asr", api_key="secret", http_client=client)
            with self.assertRaises(ASRError) as raised:
                adapter.transcribe(audio, duration=1.0)
        self.assertFalse(raised.exception.retryable)

    def test_long_audio_is_split_and_timestamps_are_merged(self) -> None:
        import subprocess
        import imageio_ffmpeg

        requests = []
        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(200, json={"text": "分段转写。"})

        client = httpx.Client(transport=httpx.MockTransport(handler))
        with tempfile.TemporaryDirectory() as temporary:
            audio = Path(temporary) / "long.wav"
            subprocess.run([
                imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono", "-t", "61", str(audio),
            ], check=True, timeout=60)
            adapter = OpenAICompatibleASRAdapter(base_url="https://example.test/v1", model="test-asr", api_key="secret", chunk_seconds=30, http_client=client)
            transcript = adapter.transcribe(audio, duration=61.0)
        self.assertEqual(3, len(requests))
        self.assertGreaterEqual(len(transcript.segments), 3)
        self.assertGreater(transcript.segments[-1].start, 30.0)

if __name__ == "__main__":
    unittest.main()