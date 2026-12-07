from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from phase0_agent.adapter import ModelResult  # noqa: E402
from phase0_agent.video.analysis import TranscriptAnalyzer  # noqa: E402
from phase0_agent.video.models import Transcript, TranscriptSegment, VideoAnalysis, VideoMetadata  # noqa: E402
from scripts.process_personal_ai_os_jobs import fallback_sections, infer_exact_excerpt, materialize_sections, notes_from_video  # noqa: E402


class CapturingAdapter:
    def __init__(self, text: str) -> None:
        self.text = text
        self.prompt = ""

    def generate_text(self, prompt: str, **kwargs) -> ModelResult:
        del kwargs
        self.prompt = prompt
        return ModelResult(text=self.text, model="test")


class LearningFeedbackGenerationTests(unittest.TestCase):
    def test_video_prompt_contains_learning_guidance_and_aggregation_rules(self) -> None:
        payload = {"one_sentence_summary": "总结", "overview": "概要", "chapters": [], "key_points": [], "knowledge_points": [], "research_questions": [], "tags": []}
        adapter = CapturingAdapter(json.dumps(payload, ensure_ascii=False))
        analyzer = TranscriptAnalyzer(adapter, chunk_chars=2000, learning_guidance="避免商业推广，按实体聚合")
        metadata = VideoMetadata(url="https://example.test/v", video_id="v1", title="测试", platform="bilibili")
        transcript = Transcript(text="测试文稿", segments=[TranscriptSegment(0, 1, "测试文稿")], source="existing_text")
        analyzer.analyze(metadata, transcript)
        self.assertIn("避免商业推广，按实体聚合", adapter.prompt)
        self.assertIn("相似结论、同一实体或同一判断只生成一张卡", adapter.prompt)
        self.assertIn("疑问不生成独立卡片", adapter.prompt)
        self.assertIn("商业推广", adapter.prompt)

    def test_fallback_sections_cover_full_text_and_keep_exact_boundaries(self) -> None:
        text = "开场介绍。第一，活性B族非常重要。B族内容较多。第二是鱼油。鱼油要看纯度。第三是辅酶Q10。第四是镁。镁影响睡眠。"
        raw = fallback_sections(text, preferred_title="补剂主题")
        materialized = materialize_sections(text, raw)
        self.assertGreaterEqual(len(materialized), 4)
        self.assertEqual(materialized[0]["start_offset"], 0)
        self.assertEqual(materialized[-1]["end_offset"], len(text))
        for item in materialized:
            self.assertIn(item["end_quote"], text)

    def test_infer_exact_excerpt_finds_exact_source_sentence(self) -> None:
        text = "开场。辅酶 Q10 是身体一切能量产生的关键，哪里需要能量，哪里就需要辅酶 Q10 的参与。结尾。"
        excerpt = infer_exact_excerpt(text, "辅酶Q10与能量代谢", "线粒体ATP需要辅酶Q10")
        self.assertIn(excerpt, text)
        self.assertIn("辅酶", excerpt)

    def test_knowledge_points_are_canonical_and_noise_is_filtered(self) -> None:
        analysis = VideoAnalysis(
            one_sentence_summary="总结",
            overview="概要",
            chapters=[],
            key_points=[{"title": "不应重复生成的论点", "explanation": "与知识卡重复"}],
            knowledge_points=[
                {"concept": "B族维生素", "definition": "水溶性维生素", "method": "优先活性形态", "takeaways": ["证据有限时标注"], "open_questions": ["活性形态对人体结局的差异有多大？"]},
                {"concept": "鱼油", "definition": "Omega-3来源", "method": "看纯度和认证"},
                {"concept": "视频含商业推广", "definition": "推广小程序", "method": "领优惠券"},
            ],
            research_questions=[
                {"question": "镁应该如何选择？", "ai_answer": "按形态和耐受性选择", "answer_basis": "AI推测"},
                {"question": "优惠券在哪里领？", "ai_answer": "视频下方", "answer_basis": "原文"},
            ],
            tags=[],
        )
        notes = notes_from_video(analysis)
        titles = [item["title"] for item in notes]
        self.assertEqual(["B族维生素", "鱼油"], titles)
        self.assertIn("进一步追问：", notes[0]["content"])
        self.assertIn("活性形态对人体结局的差异有多大？", notes[0]["content"])
        self.assertNotIn("不应重复生成的论点", titles)
        self.assertNotIn("视频含商业推广", titles)
        self.assertNotIn("优惠券在哪里领？", titles)
        self.assertNotIn("镁应该如何选择？", titles)


if __name__ == "__main__":
    unittest.main()
