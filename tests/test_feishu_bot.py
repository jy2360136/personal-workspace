from __future__ import annotations

import json
import logging
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from phase0_agent.adapter import StaticModelAdapter  # noqa: E402
from phase0_agent.config import AgentAppConfig  # noqa: E402
from phase0_agent.feishu_bot import FeishuBotService  # noqa: E402


class FakeBotCli:
    def __init__(self) -> None:
        self.created: list[tuple[str, dict]] = []
        self.updates: list[tuple[str, str, dict]] = []
        self.replies: list[tuple[str, str]] = []
        self._counter = 0

    def create_records(self, *, base_token: str, table_id: str, records, as_identity: str = "user"):
        del base_token, as_identity
        ids = []
        for record in records:
            self._counter += 1
            record_id = f"rec-{self._counter}"
            self.created.append((table_id, dict(record)))
            ids.append(record_id)
        return ids

    def batch_update(self, *, base_token: str, table_id: str, updates, as_identity: str = "user"):
        del base_token, as_identity
        for record_id, fields in updates.items():
            self.updates.append((table_id, record_id, dict(fields)))
        return {"ok": True}

    def reply_message(self, *, message_id: str, text: str, as_identity: str = "bot"):
        del as_identity
        self.replies.append((message_id, text))
        return {"ok": True}


def event(text: str, message_id: str = "om-test-1", sender: str = "ou-owner") -> dict:
    return {
        "message_id": message_id,
        "chat_id": "oc-test",
        "chat_type": "p2p",
        "sender_id": sender,
        "sender_type": "user",
        "message_type": "text",
        "content": text,
    }


class FeishuBotTests(unittest.TestCase):
    def make_config(self, temporary: str):
        config = AgentAppConfig.from_file(ROOT / "config" / "example.json")
        return replace(
            config,
            bot=replace(
                config.bot,
                allowed_sender_ids=("ou-owner",),
                state_path=Path(temporary) / "state.json",
            ),
        )

    def test_text_message_is_stored_and_processed_by_model(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            cli = FakeBotCli()
            service = FeishuBotService(
                self.make_config(temporary),
                model_adapter=StaticModelAdapter("整理后的灵感"),
                cli=cli,
            )
            result = service.handle_event(event("这是一个零散灵感"))
        self.assertEqual("inbox_card_created", result["status"])
        self.assertEqual("Inbox", cli.created[0][0])
        self.assertEqual("灵感", cli.created[0][1]["输入类型"])
        self.assertTrue(any(update[2].get("处理结果") == "整理后的灵感" for update in cli.updates))
        self.assertTrue(cli.replies and "整理后的灵感" in cli.replies[0][1])

    def test_text_message_creates_review_card(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            cli = FakeBotCli()
            service = FeishuBotService(
                self.make_config(temporary),
                model_adapter=StaticModelAdapter("整理后的灵感"),
                cli=cli,
            )
            result = service.handle_event(event("这是一个会被长期沉淀的灵感"))
        self.assertEqual("知识卡片", cli.created[1][0])
        self.assertEqual("整理后的灵感", cli.created[1][1]["AI 答案"])
        self.assertEqual(["待审核"], cli.created[1][1]["审核状态"])
        self.assertTrue(result["card_ids"])

    def test_research_command_creates_research_job(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            cli = FakeBotCli()
            service = FeishuBotService(
                self.make_config(temporary),
                model_adapter=StaticModelAdapter("不应调用"),
                cli=cli,
            )
            result = service.handle_event(event("研究：AI 对就业结构的影响"))
        self.assertEqual("research_job_created", result["status"])
        job = cli.created[1][1]
        self.assertEqual("研究", job["Job Type"])
        self.assertIn("AI 对就业结构的影响", job["输入内容"])

    def test_weekly_command_creates_review_job(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            cli = FakeBotCli()
            service = FeishuBotService(self.make_config(temporary), cli=cli)
            result = service.handle_event(event("周报"))
        self.assertEqual("review_job_created", result["status"])
        job = cli.created[1][1]
        self.assertEqual("其他", job["Job Type"])
        self.assertIn("weekly_report", job["输入内容"])

    def test_learning_path_command_creates_review_job(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            cli = FakeBotCli()
            service = FeishuBotService(self.make_config(temporary), cli=cli)
            result = service.handle_event(event("学习路径"))
        self.assertEqual("review_job_created", result["status"])
        job = cli.created[1][1]
        self.assertIn("learning_path", job["输入内容"])
    def test_wechat_article_creates_article_job(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            cli = FakeBotCli()
            service = FeishuBotService(
                self.make_config(temporary),
                model_adapter=StaticModelAdapter("不应调用"),
                cli=cli,
            )
            result = service.handle_event(event("https://mp.weixin.qq.com/s/test-article"))
        self.assertEqual("article_job_created", result["status"])
        job = cli.created[1][1]
        self.assertEqual("文章分析", job["Job Type"])
        self.assertIn("mp.weixin.qq.com", job["输入内容"])
    def test_video_url_creates_agent_job(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            cli = FakeBotCli()
            service = FeishuBotService(
                self.make_config(temporary),
                model_adapter=StaticModelAdapter("不应调用"),
                cli=cli,
            )
            result = service.handle_event(event("看看这个 https://www.bilibili.com/video/BV1test"))
        self.assertEqual("video_job_created", result["status"])
        tables = [table for table, _ in cli.created]
        self.assertEqual(["Inbox", "Agent Jobs"], tables)
        job = cli.created[1][1]
        self.assertEqual("视频处理", job["Job Type"])
        self.assertEqual("pending", job["Status"])
        self.assertIn("BV1test", job["输入内容"])
        self.assertTrue(cli.replies and "视频处理任务" in cli.replies[0][1])

    def test_backend_api_ingest_takes_priority_when_configured(self) -> None:
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self):
                return json.dumps({"ok": True, "source_id": "src-test", "message_id": "msg-test", "source_type": "video"}).encode("utf-8")

        with tempfile.TemporaryDirectory() as temporary:
            cli = FakeBotCli()
            config = self.make_config(temporary)
            config = replace(config, bot=replace(config.bot, backend_url="https://api.example.test", agent_api_token="test-token"))
            service = FeishuBotService(config, cli=cli)
            with patch("phase0_agent.feishu_bot.urllib.request.urlopen", return_value=FakeResponse()) as urlopen:
                result = service.handle_event(event("看看这个 https://www.bilibili.com/video/BV1api"))
        self.assertEqual("backend_ingested", result["status"])
        self.assertEqual("src-test", result["source_id"])
        self.assertEqual([], cli.created)
        self.assertTrue(cli.replies and "待审核队列" in cli.replies[0][1])
        request = urlopen.call_args.args[0]
        self.assertEqual("https://api.example.test/api/ingest/feishu", request.full_url)
        self.assertEqual("test-token", request.get_header("X-agent-token"))

    def test_unauthorized_sender_is_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            cli = FakeBotCli()
            service = FeishuBotService(self.make_config(temporary), cli=cli)
            result = service.handle_event(event("hello", sender="ou-other"))
        self.assertEqual("ignored", result["status"])
        self.assertEqual([], cli.created)
        self.assertEqual([], cli.replies)


    def test_model_failure_marks_inbox_failed(self) -> None:
        from phase0_agent.adapter import ModelAdapterError

        class FailingAdapter:
            def generate_text(self, *args, **kwargs):
                raise ModelAdapterError("model unavailable")

        with tempfile.TemporaryDirectory() as temporary:
            cli = FakeBotCli()
            logger = logging.getLogger("test.feishu_bot.failure")
            logger.disabled = True
            service = FeishuBotService(
                self.make_config(temporary),
                model_adapter=FailingAdapter(),
                cli=cli,
                logger=logger,
            )
            result = service.handle_event(event("需要整理的灵感"))
        self.assertEqual("failed", result["status"])
        self.assertTrue(any(update[2].get("状态") == ["失败"] for update in cli.updates))
        self.assertTrue(cli.replies and "收录失败" in cli.replies[0][1])

    def test_duplicate_message_is_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            cli = FakeBotCli()
            service = FeishuBotService(
                self.make_config(temporary),
                model_adapter=StaticModelAdapter("已整理"),
                cli=cli,
            )
            first = service.handle_event(event("第一条"))
            second = service.handle_event(event("第一条"))
        self.assertEqual("inbox_card_created", first["status"])
        self.assertEqual("duplicate", second["reason"])


if __name__ == "__main__":
    unittest.main()


