from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from phase0_agent.video.models import format_timestamp  # noqa: E402
from phase0_agent.video.subtitles import _select_bilibili_track, _select_youtube_track, parse_bilibili_subtitle_payload, parse_youtube_subtitle  # noqa: E402


class SubtitleTests(unittest.TestCase):
    def test_bilibili_subtitle_payload(self) -> None:
        segments = parse_bilibili_subtitle_payload({"body": [{"from": 0.0, "to": 1.5, "content": "第一句"}, {"from": 1.5, "to": 3.0, "content": "第二句"}]})
        self.assertEqual(2, len(segments))
        self.assertEqual("第一句", segments[0].text)
        self.assertEqual("00:01", format_timestamp(segments[0].end))

    def test_bilibili_prefers_manual_chinese(self) -> None:
        track = _select_bilibili_track([{"lan": "ai-zh", "lan_doc": "中文（AI）", "subtitle_url": "https://example/a"}, {"lan": "zh-CN", "lan_doc": "中文（简体）", "subtitle_url": "https://example/b"}])
        self.assertIsNotNone(track)
        self.assertEqual("zh-CN", track["lan"])

    def test_youtube_json3_parser(self) -> None:
        payload = {"events": [{"tStartMs": 1000, "dDurationMs": 2000, "segs": [{"utf8": "你好"}, {"utf8": " 世界"}]}, {"tStartMs": 3000, "dDurationMs": 1000, "segs": [{"utf8": "下一句"}]}]}
        segments = parse_youtube_subtitle(json.dumps(payload), hint="json3")
        self.assertEqual(2, len(segments))
        self.assertEqual("你好 世界", segments[0].text)
        self.assertEqual(3.0, segments[1].start)

    def test_youtube_vtt_parser(self) -> None:
        vtt = "WEBVTT\n\n00:00:01.000 --> 00:00:03.000\n<v Speaker>你好世界</v>\n\n00:00:03.000 --> 00:00:04.000\n下一句\n"
        segments = parse_youtube_subtitle(vtt)
        self.assertEqual(2, len(segments))
        self.assertEqual("你好世界", segments[0].text)

    def test_youtube_language_priority(self) -> None:
        selected = _select_youtube_track({"en": [{"ext": "vtt", "url": "https://example/en"}], "zh-CN": [{"ext": "vtt", "url": "https://example/zh-vtt"}, {"ext": "json3", "url": "https://example/zh-json"}]})
        self.assertIsNotNone(selected)
        self.assertEqual("zh-CN", selected[1])
        self.assertEqual("https://example/zh-json", selected[0])


if __name__ == "__main__":
    unittest.main()