from __future__ import annotations

import json
import sys
import unittest
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from phase0_agent.adapter import StaticModelAdapter  # noqa: E402
from phase0_agent.agent_jobs import AgentJob, Checkpoint, JobStatus  # noqa: E402
from phase0_agent.agent_runner import ExecutionContext  # noqa: E402
from phase0_agent.article import ArticleDocument  # noqa: E402
from phase0_agent.article_executor import ArticleExecutor  # noqa: E402
from phase0_agent.config import AgentAppConfig  # noqa: E402
from phase0_agent.device import DeviceIdentity  # noqa: E402
from phase0_agent.keyword import canonical_keyword, extract_keywords  # noqa: E402


class MemoryCli:
    def __init__(self):
        self.tables = {}
        self.created = []
        self.updates = []
        self.documents = []
        self.counter = 0

    def create_records(self, *, base_token, table_id, records, as_identity="bot"):
        del base_token, as_identity
        ids = []
        for record in records:
            self.counter += 1
            record_id = f"rec-{self.counter}"
            self.tables.setdefault(table_id, []).append({"record_id": record_id, **record})
            self.created.append((table_id, dict(record)))
            ids.append(record_id)
        return ids

    def list_records(self, *, base_token, table_id, fields, limit=200, as_identity="bot"):
        del base_token, fields, limit, as_identity
        return [dict(item) for item in self.tables.get(table_id, [])]

    def batch_update(self, *, base_token, table_id, updates, as_identity="bot"):
        del base_token, as_identity
        for record_id, values in updates.items():
            self.updates.append((table_id, record_id, dict(values)))

    def create_document(self, *, title, content, doc_format="markdown", parent_position="my_library"):
        del doc_format, parent_position
        self.documents.append((title, content))
        return {"url": "https://doc.example/article"}


class FakeRepo:
    def __init__(self, job):
        self.job = job

    def checkpoint(self, job, checkpoint: Checkpoint):
        self.job = replace(self.job, checkpoint={"stage": checkpoint.stage, "metadata": checkpoint.metadata}, current_stage=checkpoint.stage, progress=checkpoint.progress)
        return self.job

    def is_cancelled(self, job):
        del job
        return False


class FakeExtractor:
    def extract(self, url):
        return ArticleDocument(url=url, title="微信公众号测试文章", text="这是一篇用于测试的微信公众号文章正文。" * 30, author="作者", site="微信公众号")


class ArticleTests(unittest.TestCase):
    def test_keyword_canonicalization_merges_related_learning_terms(self):
        self.assertEqual("AI学习", canonical_keyword("AI时代的自我学习"))
        self.assertEqual("AI学习", canonical_keyword("AI时代的学习"))
        keywords = extract_keywords("AI时代的学习需要个人知识管理，知识管理需要持续复盘。", limit=8)
        self.assertTrue(keywords)

    def test_article_executor_writes_source_cards_and_inbox(self):
        config = AgentAppConfig.from_file(ROOT / "config" / "example.json")
        cli = MemoryCli()
        job = AgentJob(record_id="rec-job", job_id="job-article", job_type="文章分析", title="文章分析", input_content=json.dumps({"url": "https://mp.weixin.qq.com/s/test", "inbox_id": "rec-inbox"}, ensure_ascii=False), status=JobStatus.PROCESSING.value, priority="P1", claimed_by="dev", claim_token="token", claim_count=1, lease_expires_at=None, last_heartbeat_at=None, current_stage="starting", progress=0, checkpoint={}, result_document="", error_message="", retry_count=0, max_retry=3, started_at=None, completed_at=None)
        repo = FakeRepo(job)
        context = ExecutionContext(job=job, device=DeviceIdentity("dev", "pc", "host"), repository=repo, checkpoint_version="1")
        adapter = StaticModelAdapter(json.dumps({"summary": "文章摘要", "keywords": ["AI学习", "知识管理"], "insights": [{"title": "观点", "content": "说明"}], "questions": [{"question": "问题？", "reason": "原因", "priority": "P1"}]}, ensure_ascii=False))
        result = ArticleExecutor(config, adapter, cli=cli, extractor=FakeExtractor()).execute(context)
        self.assertEqual("https://doc.example/article", result.result_document)
        self.assertTrue(any(table == config.tables.sources for table, _ in cli.created))
        card_records = [record for table, record in cli.created if table == config.tables.knowledge_cards]
        self.assertEqual(2, len(card_records))
        self.assertEqual({"要点", "问题"}, {record["卡片类型"][0] for record in card_records})
        self.assertFalse(any(table == config.tables.notes for table, _ in cli.created))
        self.assertFalse(any(table == config.tables.questions for table, _ in cli.created))
        self.assertTrue(any(table == config.tables.inbox for table, _, _ in cli.updates))


if __name__ == "__main__":
    unittest.main()
