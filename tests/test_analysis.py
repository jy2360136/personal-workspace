from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from phase0_agent.adapter import StaticModelAdapter  # noqa: E402
from phase0_agent.video.analysis import TranscriptAnalyzer, render_analysis_markdown  # noqa: E402
from phase0_agent.video.models import Transcript, TranscriptSegment, VideoMetadata  # noqa: E402


ANALYSIS = {
    "one_sentence_summary": "一句话总结",
    "overview": "视频概要",
    "chapters": [{"title": "开场", "start": 0, "end": 10, "summary": "章节概要", "key_points": ["观点A"]}],
    "key_points": [{"title": "观点A", "explanation": "解释A", "source_timestamps": [0]}],
    "knowledge_points": [{"concept": "概念A", "definition": "定义A", "method": "方法A", "example": "案例A", "takeaways": ["经验A"]}],
    "research_questions": [{"question": "问题A？", "reason": "原因A", "priority": "P1"}],
    "tags": ["标签A"],
}


class AnalysisTests(unittest.TestCase):
    def test_local_qwen_transcript_omits_fake_chapter_timestamps(self) -> None:
        adapter = StaticModelAdapter(json.dumps(ANALYSIS, ensure_ascii=False))
        metadata = VideoMetadata(url="https://example.test/v", video_id="v1", title="本地转写", platform="bilibili", duration=10)
        transcript = Transcript(
            text="第一句话。第二句话。",
            segments=[TranscriptSegment(0, 5, "第一句话。"), TranscriptSegment(5, 10, "第二句话。")],
            source="local_qwen3_asr",
        )
        analysis = TranscriptAnalyzer(adapter, chunk_chars=2000).analyze(metadata, transcript)
        markdown = render_analysis_markdown(metadata, transcript, analysis)
        self.assertNotIn("[00:00 - 00:00]", markdown)
        self.assertIn("只保留纯净文稿，不提供可靠时间戳", markdown)

    def test_structured_analysis_and_markdown(self) -> None:
        adapter = StaticModelAdapter(json.dumps(ANALYSIS, ensure_ascii=False))
        metadata = VideoMetadata(url="https://example.test/v", video_id="v1", title="测试视频", platform="youtube", duration=10)
        transcript = Transcript(text="第一句话。第二句话。", segments=[TranscriptSegment(0, 5, "第一句话。"), TranscriptSegment(5, 10, "第二句话。")], source="youtube_subtitle")
        analysis = TranscriptAnalyzer(adapter, chunk_chars=2000).analyze(metadata, transcript)
        markdown = render_analysis_markdown(metadata, transcript, analysis)
        self.assertEqual("一句话总结", analysis.one_sentence_summary)
        self.assertIn("## 章节目录", markdown)
        self.assertIn("问题A？", markdown)
        self.assertIn("00:00 - 00:10", markdown)


if __name__ == "__main__":
    unittest.main()