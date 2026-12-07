from __future__ import annotations

import sys
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from phase0_agent.adapter import ModelAdapterError, ModelResult, StaticModelAdapter  # noqa: E402
from phase0_agent.sync import FieldMap, SyncConfig, SyncRunner  # noqa: E402


class FakeCli:
    def __init__(self, records: list[dict[str, Any]]) -> None:
        self.records = records
        self.updates: list[dict[str, dict[str, Any]]] = []

    def list_records(self, **kwargs) -> list[dict[str, Any]]:
        del kwargs
        return list(self.records)

    def batch_update(self, **kwargs) -> dict[str, Any]:
        self.updates.append(kwargs["updates"])
        return {"ok": True}


class FailingAdapter(StaticModelAdapter):
    def generate_text(self, prompt: str, **kwargs) -> ModelResult:
        del prompt, kwargs
        raise ModelAdapterError("model unavailable")


def make_config(record_ids: tuple[str, ...] = ()) -> SyncConfig:
    return SyncConfig(
        base_token="base-test",
        table_id="tbl-test",
        fields=FieldMap(
            title="标题",
            input="内容",
            source_url="链接",
            status="处理状态",
            pending_status="待处理",
            processing_status="处理中",
            completed_status="已处理",
            failed_status="失败",
            output="整理结果",
            error="错误信息",
            processed_at="处理时间",
        ),
        record_ids=record_ids,
    )


class SyncRunnerTests(unittest.TestCase):
    def test_pending_record_is_processed_and_written_back(self) -> None:
        record = {
            "record_id": "rec1",
            "标题": "灵感",
            "内容": "做一个本地知识整理 Agent",
            "链接": "",
            "处理状态": ["待处理"],
        }
        cli = FakeCli([record])
        report = SyncRunner(make_config(), StaticModelAdapter("整理结果"), cli=cli).run_once()
        self.assertTrue(report["ok"])
        self.assertEqual(1, report["processed"])
        self.assertEqual(2, len(cli.updates))
        final = cli.updates[-1]["rec1"]
        self.assertEqual("整理结果", final["整理结果"])
        self.assertEqual(["已处理"], final["处理状态"])
        self.assertEqual("", final["错误信息"])

    def test_non_pending_record_is_skipped(self) -> None:
        record = {
            "record_id": "rec1",
            "内容": "已经处理过的内容",
            "处理状态": ["已处理"],
        }
        cli = FakeCli([record])
        report = SyncRunner(make_config(), StaticModelAdapter(), cli=cli).run_once()
        self.assertEqual(0, report["candidates"])
        self.assertEqual([], cli.updates)

    def test_dry_run_does_not_write(self) -> None:
        record = {"record_id": "rec1", "内容": "待处理", "处理状态": ["待处理"]}
        cli = FakeCli([record])
        report = SyncRunner(make_config(), StaticModelAdapter(), cli=cli).run_once(
            dry_run=True
        )
        self.assertEqual(1, report["candidates"])
        self.assertEqual(0, report["processed"])
        self.assertEqual([], cli.updates)

    def test_model_failure_marks_record_failed(self) -> None:
        record = {"record_id": "rec1", "内容": "会失败", "处理状态": ["待处理"]}
        cli = FakeCli([record])
        report = SyncRunner(make_config(), FailingAdapter(), cli=cli).run_once()
        self.assertFalse(report["ok"])
        self.assertEqual(1, report["failed"])
        self.assertEqual(["失败"], cli.updates[-1]["rec1"]["处理状态"])
        self.assertIn("model unavailable", cli.updates[-1]["rec1"]["错误信息"])


if __name__ == "__main__":
    unittest.main()