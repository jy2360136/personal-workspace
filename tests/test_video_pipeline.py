from __future__ import annotations

import json
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from phase0_agent.adapter import StaticModelAdapter  # noqa: E402
from phase0_agent.agent_jobs import AgentJob, Checkpoint, JobStatus  # noqa: E402
from phase0_agent.agent_runner import ExecutionContext  # noqa: E402
from phase0_agent.config import AgentAppConfig  # noqa: E402
from phase0_agent.device import DeviceIdentity  # noqa: E402
from phase0_agent.video.models import Transcript, TranscriptSegment, VideoAnalysis, VideoMetadata  # noqa: E402
from phase0_agent.video.pipeline import VideoPipeline  # noqa: E402
from phase0_agent.video.writer import FeishuVideoWriter  # noqa: E402

ANALYSIS = {"one_sentence_summary": "总结", "overview": "概要", "chapters": [], "key_points": [], "knowledge_points": [], "research_questions": [], "tags": []}


class FakeRepo:
    def __init__(self, job): self.job = job
    def checkpoint(self, job, checkpoint: Checkpoint):
        self.job = replace(self.job, checkpoint={"stage": checkpoint.stage, "metadata": checkpoint.metadata}, current_stage=checkpoint.stage, progress=checkpoint.progress)
        return self.job
    def is_cancelled(self, job): return False


class FakeMedia:
    def probe(self, url):
        return VideoMetadata(url=url, video_id="v1", title="视频", platform="youtube", duration=60)
    def download_audio(self, url, output_dir):
        raise AssertionError("subtitle should avoid audio download")


class FakeSubtitles:
    def fetch(self, metadata):
        return Transcript(text="第一句。第二句。", segments=[TranscriptSegment(0, 30, "第一句。"), TranscriptSegment(30, 60, "第二句。")], source="youtube_subtitle", language="zh-CN")


class NoSubtitles:
    def fetch(self, metadata):
        del metadata
        return None


class FakeASR:
    def __init__(self):
        self.called_with = None

    def transcribe(self, audio_path, *, duration=None, language=None):
        self.called_with = (audio_path, duration, language)
        return Transcript(text="本地转写。", segments=[TranscriptSegment(0, 60, "本地转写。")], source="local_qwen3_asr", language="Chinese")


class FakeWriter:
    def __init__(self):
        self.study_calls = 0

    def create_study_document(self, **kwargs):
        del kwargs
        self.study_calls += 1
        return "https://doc/study"

    def write(self, **kwargs):
        del kwargs
        return {"source_id": "youtube-v1", "study_document": "https://doc/study", "notes_created": 0, "questions_created": 0}



class WriterMemoryCli:
    def __init__(self):
        self.tables = {"Sources": [], "Notes": [], "Questions": [], "知识卡片": []}
        self.documents = []
        self.counter = 0

    def create_document(self, *, title, content, doc_format="markdown", parent_position="my_library"):
        del doc_format, parent_position
        self.documents.append((title, content))
        return {"url": "https://doc/study"}

    def create_records(self, *, base_token, table_id, records, as_identity="user"):
        del base_token, as_identity
        ids = []
        for record in records:
            self.counter += 1
            record_id = f"rec-{self.counter}"
            self.tables[table_id].append({"record_id": record_id, **record})
            ids.append(record_id)
        return ids

    def list_records(self, *, base_token, table_id, fields, limit=200, as_identity="user"):
        del base_token, fields, limit, as_identity
        return [dict(item) for item in self.tables[table_id]]

    def batch_update(self, *, base_token, table_id, updates, as_identity="user"):
        del base_token, as_identity
        for record_id, values in updates.items():
            for item in self.tables[table_id]:
                if item["record_id"] == record_id:
                    item.update(values)


class VideoPipelineTests(unittest.TestCase):
    def test_pipeline_reuses_existing_audio_after_interrupted_asr(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = AgentAppConfig.from_file(ROOT / "config" / "example.json")
            config = replace(base, agent=replace(base.agent, work_root=Path(temporary)))
            job = AgentJob(record_id="rec", job_id="job-resume", job_type="视频处理", title="视频", input_content="https://youtube.com/watch?v=v1", status=JobStatus.PROCESSING.value, priority="P1", claimed_by="dev", claim_token="token", claim_count=1, lease_expires_at=None, last_heartbeat_at=None, current_stage="asr", progress=50, checkpoint={}, result_document="", error_message="", retry_count=0, max_retry=3, started_at=None, completed_at=None)
            repo = FakeRepo(job)
            context = ExecutionContext(job=job, device=DeviceIdentity("dev", "pc", "host"), repository=repo, checkpoint_version="1")
            dirs = {name: Path(temporary) / name for name in ("audio", "transcript", "output", "input", "checkpoint")}
            for directory in dirs.values():
                directory.mkdir(parents=True, exist_ok=True)
            audio = dirs["audio"] / "audio.mp3"
            audio.write_bytes(b"existing-audio")
            asr = FakeASR()
            pipeline = VideoPipeline(
                config=config,
                model_adapter=StaticModelAdapter(json.dumps(ANALYSIS, ensure_ascii=False)),
                media=FakeMedia(),
                subtitle_service=NoSubtitles(),
                asr_adapter=asr,
                writer=FakeWriter(),
            )
            transcript = pipeline._load_or_fetch_transcript(context, dirs, FakeMedia().probe("https://youtube.com/watch?v=v1"), {"video_probe", "audio_download"})
            self.assertEqual("local_qwen3_asr", transcript.source)
            self.assertEqual(audio, asr.called_with[0])
            self.assertTrue((dirs["transcript"] / "transcript.json").exists())

    def test_pipeline_uses_platform_subtitle_and_writes_documents(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = AgentAppConfig.from_file(ROOT / "config" / "example.json")
            config = replace(base, agent=replace(base.agent, work_root=Path(temporary)))
            job = AgentJob(record_id="rec", job_id="job-video", job_type="视频处理", title="视频", input_content="https://youtube.com/watch?v=v1", status=JobStatus.PROCESSING.value, priority="P1", claimed_by="dev", claim_token="token", claim_count=1, lease_expires_at=None, last_heartbeat_at=None, current_stage="starting", progress=0, checkpoint={}, result_document="", error_message="", retry_count=0, max_retry=3, started_at=None, completed_at=None)
            repo = FakeRepo(job)
            context = ExecutionContext(job=job, device=DeviceIdentity("dev", "pc", "host"), repository=repo, checkpoint_version="1")
            writer = FakeWriter()
            pipeline = VideoPipeline(config=config, model_adapter=StaticModelAdapter(json.dumps(ANALYSIS, ensure_ascii=False)), media=FakeMedia(), subtitle_service=FakeSubtitles(), writer=writer)
            result = pipeline.execute(context)
            self.assertEqual("https://doc/study", result.result_document)
            self.assertEqual(1, writer.study_calls)
            self.assertTrue((Path(temporary) / "job-video" / "transcript" / "transcript.json").exists())
            self.assertTrue((Path(temporary) / "job-video" / "output" / "analysis.md").exists())

    def test_writer_creates_one_study_document_and_review_cards(self) -> None:
        config = AgentAppConfig.from_file(ROOT / "config" / "example.json")
        cli = WriterMemoryCli()
        writer = FeishuVideoWriter(config, cli=cli)
        metadata = VideoMetadata(url="https://youtube.com/watch?v=v1", video_id="v1", title="视频", platform="youtube", duration=60)
        transcript = Transcript(text="第一句。", segments=[TranscriptSegment(0, 60, "第一句。")], source="youtube_subtitle")
        analysis = VideoAnalysis(
            one_sentence_summary="总结",
            overview="概要",
            chapters=[],
            key_points=[],
            knowledge_points=[{"concept": "概念", "definition": "定义"}],
            research_questions=[{"question": "问题？", "reason": "原因", "priority": "P1"}],
            tags=["标签"],
            raw={},
        )
        result = writer.write(
            metadata=metadata,
            transcript=transcript,
            analysis=analysis,
            transcript_markdown="# 字幕\n第一句。",
            analysis_markdown="# 分析\n总结",
            job_id="job-1",
        )
        self.assertEqual("https://doc/study", result["study_document"])
        self.assertEqual(1, len(cli.documents))
        cards = cli.tables["知识卡片"]
        self.assertEqual(2, len(cards))
        self.assertEqual({"要点", "问题"}, {item["卡片类型"][0] for item in cards})
        self.assertTrue(all(item["审核状态"] == ["待审核"] for item in cards))
        self.assertFalse(cli.tables["Notes"])
        self.assertFalse(cli.tables["Questions"])
        source = cli.tables["Sources"][0]
        self.assertEqual(", ".join(item["Card ID"] for item in cards), source["Card IDs"])


if __name__ == "__main__":
    unittest.main()

