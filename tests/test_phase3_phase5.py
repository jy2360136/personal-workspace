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
from phase0_agent.creation import CreationExecutor  # noqa: E402
from phase0_agent.device import DeviceIdentity  # noqa: E402
from phase0_agent.knowledge import KnowledgeService  # noqa: E402
from phase0_agent.knowledge_index import KnowledgeIndex  # noqa: E402
from phase0_agent.research import ResearchExecutor  # noqa: E402
from phase0_agent.review import ReviewService  # noqa: E402
from phase0_agent.web_research import ExternalDocument  # noqa: E402


class MemoryCli:
    def __init__(self, config):
        self.config = config
        self.tables: dict[str, list[dict]] = {}
        self.created: list[tuple[str, dict]] = []
        self.updates: list[tuple[str, str, dict]] = []
        self.documents: list[tuple[str, str]] = []
        self._counter = 0

    def create_records(self, *, base_token, table_id, records, as_identity="bot"):
        del base_token, as_identity
        ids = []
        rows = self.tables.setdefault(table_id, [])
        for record in records:
            self._counter += 1
            record_id = f"rec-{self._counter}"
            row = {"record_id": record_id, **dict(record)}
            rows.append(row)
            self.created.append((table_id, dict(record)))
            ids.append(record_id)
        return ids

    def list_records(self, *, base_token, table_id, fields, limit=200, as_identity="bot"):
        del base_token, fields, limit, as_identity
        return [dict(row) for row in self.tables.get(table_id, [])]

    def batch_update(self, *, base_token, table_id, updates, as_identity="bot"):
        del base_token, as_identity
        for record_id, values in updates.items():
            self.updates.append((table_id, record_id, dict(values)))
            for row in self.tables.get(table_id, []):
                if row.get("record_id") == record_id:
                    row.update(values)
        return {"ok": True}

    def create_document(self, *, title, content, doc_format="markdown", parent_position="my_library"):
        del doc_format, parent_position
        self.documents.append((title, content))
        return {"url": f"https://doc.example/{len(self.documents)}"}


class FakeRepo:
    def __init__(self, job):
        self.job = job

    def checkpoint(self, job, checkpoint: Checkpoint):
        self.job = replace(self.job, checkpoint={"stage": checkpoint.stage, "metadata": checkpoint.metadata}, current_stage=checkpoint.stage, progress=checkpoint.progress)
        return self.job

    def is_cancelled(self, job):
        del job
        return False


def make_job(input_content: str) -> AgentJob:
    return AgentJob(record_id="rec-job", job_id="job-phase", job_type="研究", title="阶段任务", input_content=input_content, status=JobStatus.PROCESSING.value, priority="P1", claimed_by="dev", claim_token="token", claim_count=1, lease_expires_at=None, last_heartbeat_at=None, current_stage="starting", progress=0, checkpoint={}, result_document="", error_message="", retry_count=0, max_retry=3, started_at=None, completed_at=None)


class FakeCollector:
    def collect(self, query, *, urls=(), limit=5):
        del query, urls, limit
        return [ExternalDocument(title="来源 A", url="https://example.com/a", text="这是一段外部研究资料。", snippet="外部研究资料摘要")]


class Phase3To5Tests(unittest.TestCase):
    def setUp(self):
        self.config = AgentAppConfig.from_file(ROOT / "config" / "example.json")
        self.cli = MemoryCli(self.config)

    def context(self, input_content: str):
        job = make_job(input_content)
        repo = FakeRepo(job)
        return ExecutionContext(job=job, device=DeviceIdentity("dev", "pc", "host"), repository=repo, checkpoint_version="1")

    def test_thought_and_topic_link(self):
        service = KnowledgeService(self.config, cli=self.cli)
        thought = service.record_thought(content="持续记录可以减少遗忘", title="记录灵感", inbox_id="rec-inbox", ai_summary="整理结果")
        promoted = service.promote_thought(thought["thought_id"], topic_name="知识管理")
        self.assertEqual("知识管理", promoted["topic_id"].split("-")[0] if promoted["topic_id"].startswith("topic") else promoted["topic_id"])
        self.assertTrue(any(table == self.config.tables.topics for table, _ in self.cli.created))
        self.assertTrue(any(table == self.config.tables.knowledge_links for table, _ in self.cli.created))

    def test_knowledge_index_search(self):
        self.cli.tables[self.config.tables.notes] = [{"record_id": "rec-note", "Note ID": "note-1", "标题": "OIDC 身份认证", "内容": "OAuth 负责授权，OIDC 通过 ID Token 回答用户是谁。", "标签": "认证"}]
        with tempfile.TemporaryDirectory() as temporary:
            db = Path(temporary) / "index.sqlite3"
            index = KnowledgeIndex(self.config, db_path=db, cli=self.cli)
            result = index.rebuild()
            hits = index.search("OIDC 身份认证")
        self.assertEqual(1, result["indexed"])
        self.assertTrue(hits)
        self.assertEqual("note-1", hits[0]["doc_id"])

    def test_research_executor_creates_evidence_and_report(self):
        topic_id = "topic-research"
        note_id = "note-1"
        self.cli.tables[self.config.tables.topics] = [{"record_id": "rec-topic", "Topic ID": topic_id, "主题名称": "研究主题", "类型": "研究主题", "描述": "需要研究的问题", "状态": "探索中"}]
        self.cli.tables[self.config.tables.notes] = [{"record_id": "rec-note", "Note ID": note_id, "标题": "已有笔记", "内容": "已有知识", "标签": "测试"}]
        self.cli.tables[self.config.tables.knowledge_links] = [{"record_id": "rec-link", "Link ID": "link-1", "From Type": "note", "From ID": note_id, "Relation": "related_to", "To Type": "topic", "To ID": topic_id, "Confidence": 1.0}]
        adapter = StaticModelAdapter("研究计划和报告内容")
        executor = ResearchExecutor(self.config, adapter, cli=self.cli, collector=FakeCollector())
        result = executor.execute(self.context(json.dumps({"query": "研究问题", "topic_id": topic_id}, ensure_ascii=False)))
        self.assertTrue(result.result_document.startswith("https://doc.example/"))
        self.assertTrue(any(table == self.config.tables.evidence for table, _ in self.cli.created))

    def test_creation_executor_creates_draft(self):
        topic_id = "topic-create"
        self.cli.tables[self.config.tables.topics] = [{"record_id": "rec-topic", "Topic ID": topic_id, "主题名称": "创作主题", "类型": "创作选题", "描述": "主题说明", "状态": "待创作"}]
        executor = CreationExecutor(self.config, StaticModelAdapter("创作内容"), cli=self.cli)
        result = executor.execute(self.context(json.dumps({"title": "测试文章", "topic_id": topic_id, "content_type": "文章"}, ensure_ascii=False)))
        self.assertTrue(result.result_document.startswith("https://doc.example/"))
        self.assertTrue(any(table == self.config.tables.drafts for table, _ in self.cli.created))

    def test_review_service_weekly_report_and_due(self):
        self.cli.tables[self.config.tables.notes] = [{"record_id": "rec-note", "Note ID": "note-review", "标题": "复习笔记", "内容": "需要复习", "Review Count": 0, "Review Due At": "2026-01-01 00:00:00"}]
        service = ReviewService(self.config, StaticModelAdapter("周报内容"), cli=self.cli)
        report = service.generate_report("weekly")
        self.assertTrue(report["document"].startswith("https://doc.example/"))
        self.assertTrue(service.due_reviews())
        marked = service.mark_reviewed("note-review")
        self.assertEqual(1, marked["review_count"])


    def test_review_gaps_creates_questions_and_links_topics(self):
        topic_id = "topic-gap"
        self.cli.tables[self.config.tables.topics] = [{"record_id": "rec-topic", "Topic ID": topic_id, "主题名称": "证据不足主题", "状态": "探索中", "Evidence IDs": ""}]
        service = ReviewService(self.config, StaticModelAdapter("缺口分析"), cli=self.cli)
        result = service.knowledge_gaps(limit=2, priority="P2")
        self.assertTrue(result["document"].startswith("https://doc.example/"))
        self.assertTrue(result["created_questions"])
        created_question = result["created_questions"][0]
        self.assertEqual(topic_id, created_question["topic_id"])
        self.assertTrue(any(table == self.config.tables.questions for table, _ in self.cli.created))

    def test_review_topics_links_unclassified_note(self):
        self.cli.tables[self.config.tables.notes] = [{"record_id": "rec-note", "Note ID": "note-topic", "标题": "待归类笔记", "内容": "笔记内容", "Topic IDs": ""}]
        service = ReviewService(self.config, StaticModelAdapter(""), cli=self.cli)
        result = service.suggest_topics(limit=2)
        self.assertTrue(result["created_topics"])
        self.assertEqual("note-topic", result["created_topics"][0]["record_id"])
        self.assertTrue(any(table == self.config.tables.knowledge_links for table, _ in self.cli.created))
    def test_review_topic_relations_use_shared_knowledge(self):
        t1, t2 = "topic-a", "topic-b"
        self.cli.tables[self.config.tables.topics] = [
            {"record_id": "rec-a", "Topic ID": t1, "主题名称": "主题 A", "状态": "探索中"},
            {"record_id": "rec-b", "Topic ID": t2, "主题名称": "主题 B", "状态": "探索中"},
        ]
        self.cli.tables[self.config.tables.knowledge_links] = [
            {"record_id": "link-a", "Link ID": "link-a", "From Type": "note", "From ID": "note-1", "Relation": "supports", "To Type": "topic", "To ID": t1, "Confidence": 1.0},
            {"record_id": "link-b", "Link ID": "link-b", "From Type": "note", "From ID": "note-1", "Relation": "supports", "To Type": "topic", "To ID": t2, "Confidence": 1.0},
        ]
        service = ReviewService(self.config, StaticModelAdapter(""), cli=self.cli)
        result = service.topic_relations(limit=5)
        self.assertTrue(result["relations"])
        self.assertEqual(1.0, result["relations"][0]["confidence"])

    def test_review_viewpoint_and_learning_path_generate_documents(self):
        self.cli.tables[self.config.tables.thoughts] = [{"record_id": "rec-thought", "Thought ID": "thought-1", "标题": "早期观点", "内容": "观点内容", "类型": ["观点"], "Updated At": "2026-01-01 00:00:00"}]
        service = ReviewService(self.config, StaticModelAdapter(""), cli=self.cli)
        evolution = service.viewpoint_evolution()
        path = service.learning_path()
        self.assertTrue(evolution["document"].startswith("https://doc.example/"))
        self.assertTrue(path["document"].startswith("https://doc.example/"))
if __name__ == "__main__":
    unittest.main()


