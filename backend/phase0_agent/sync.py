from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Mapping
from zoneinfo import ZoneInfo

from .adapter import ModelAdapter, ModelAdapterError, ModelResult
from .feishu_cli import FeishuCliError, LarkCli

SHANGHAI = ZoneInfo("Asia/Shanghai")


@dataclass(frozen=True)
class FieldMap:
    input: str
    output: str
    title: str | None = None
    source_url: str | None = None
    transcript: str | None = None
    status: str | None = None
    pending_status: str = "待处理"
    processing_status: str | None = "处理中"
    completed_status: str = "已处理"
    failed_status: str | None = "失败"
    error: str | None = None
    processed_at: str | None = None

    def projected_fields(self) -> list[str]:
        names = [self.input, self.output]
        for value in (
            self.title,
            self.source_url,
            self.transcript,
            self.status,
            self.error,
            self.processed_at,
        ):
            if value and value not in names:
                names.append(value)
        return names

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> "FieldMap":
        input_field = value.get("input")
        output_field = value.get("output")
        if not isinstance(input_field, str) or not input_field:
            raise ValueError("fields.input is required")
        if not isinstance(output_field, str) or not output_field:
            raise ValueError("fields.output is required")
        return cls(
            input=input_field,
            output=output_field,
            title=_optional_str(value.get("title")),
            source_url=_optional_str(value.get("source_url")),
            transcript=_optional_str(value.get("transcript")),
            status=_optional_str(value.get("status")),
            pending_status=str(value.get("pending_status") or "待处理"),
            processing_status=_optional_str(value.get("processing_status")),
            completed_status=str(value.get("completed_status") or "已处理"),
            failed_status=_optional_str(value.get("failed_status")),
            error=_optional_str(value.get("error")),
            processed_at=_optional_str(value.get("processed_at")),
        )


@dataclass(frozen=True)
class SyncConfig:
    base_token: str
    table_id: str
    fields: FieldMap
    limit: int = 20
    record_ids: tuple[str, ...] = field(default_factory=tuple)
    max_input_chars: int = 60_000

    @classmethod
    def from_file(cls, path: Path) -> "SyncConfig":
        value = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value, dict):
            raise ValueError("sync config must be a JSON object")
        return cls.from_mapping(value)

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> "SyncConfig":
        base_token = value.get("base_token")
        table_id = value.get("table_id")
        fields_value = value.get("fields")
        if not isinstance(base_token, str) or not base_token:
            raise ValueError("base_token is required")
        if not isinstance(table_id, str) or not table_id:
            raise ValueError("table_id is required")
        if not isinstance(fields_value, dict):
            raise ValueError("fields must be an object")
        record_ids = value.get("record_ids")
        parsed_ids = (
            tuple(str(item) for item in record_ids if item)
            if isinstance(record_ids, list)
            else ()
        )
        return cls(
            base_token=base_token,
            table_id=table_id,
            fields=FieldMap.from_mapping(fields_value),
            limit=max(1, min(int(value.get("limit") or 20), 2000)),
            record_ids=parsed_ids,
            max_input_chars=max(1000, int(value.get("max_input_chars") or 60_000)),
        )


class RecordProcessor:
    def __init__(
        self,
        adapter: ModelAdapter,
        fields: FieldMap,
        *,
        max_input_chars: int = 60_000,
    ) -> None:
        self._adapter = adapter
        self._fields = fields
        self._max_input_chars = max_input_chars

    def process(self, record: Mapping[str, Any]) -> ModelResult:
        context = self._build_context(record)
        prompt = f"""你是一个个人知识与灵感整理助手。请把下面的记录整理成可长期保存的中文 Markdown 笔记。

输出结构：
## 一句话摘要
## 核心要点
## 可执行下一步
## 建议标签
## 处理说明

规则：
1. 忠实保留用户原意，不编造事实、链接内容或视频情节。
2. 如果只有视频/网页链接而没有字幕或正文，明确说明“未获取到链接正文”，只基于标题和用户备注整理。
3. 如果有字幕或转写，提炼重点、论据、结论和行动项。
4. 零散灵感需要合并重复点，但不要删除有价值的细节。
5. 语言简洁，直接输出 Markdown，不要添加代码块围栏。

记录上下文：
{context}
"""
        return self._adapter.generate_text(
            prompt,
            instructions="你是严谨的中文个人知识管理助手。",
            max_output_tokens=1024,
        )

    def _build_context(self, record: Mapping[str, Any]) -> str:
        parts: list[str] = []
        if self._fields.title:
            parts.append(f"标题：{_cell_text(record.get(self._fields.title))}")
        parts.append(f"内容：{_cell_text(record.get(self._fields.input))}")
        if self._fields.source_url:
            parts.append(f"链接：{_cell_text(record.get(self._fields.source_url))}")
        if self._fields.transcript:
            transcript = _cell_text(record.get(self._fields.transcript))
            if transcript:
                parts.append(f"字幕/转写：\n{transcript}")
        context = "\n\n".join(part for part in parts if part.strip())
        if len(context) > self._max_input_chars:
            context = context[: self._max_input_chars] + "\n\n[内容已截断]"
        return context


class SyncRunner:
    def __init__(
        self,
        config: SyncConfig,
        adapter: ModelAdapter,
        *,
        cli: LarkCli | None = None,
    ) -> None:
        self._config = config
        self._adapter = adapter
        self._cli = cli or LarkCli()
        self._processor = RecordProcessor(
            adapter, config.fields, max_input_chars=config.max_input_chars
        )

    def run_once(self, *, dry_run: bool = False) -> dict[str, Any]:
        records = self._cli.list_records(
            base_token=self._config.base_token,
            table_id=self._config.table_id,
            fields=self._config.fields.projected_fields(),
            limit=self._config.limit,
        )
        candidates = [record for record in records if self._is_candidate(record)]

        report: dict[str, Any] = {
            "ok": True,
            "dry_run": dry_run,
            "scanned": len(records),
            "candidates": len(candidates),
            "processed": 0,
            "failed": 0,
            "items": [],
        }

        for record in candidates:
            record_id = str(record.get("record_id") or "")
            if not record_id:
                continue
            if dry_run:
                report["items"].append(
                    {"record_id": record_id, "status": "would_process"}
                )
                continue

            try:
                if self._config.fields.status and self._config.fields.processing_status:
                    self._cli.batch_update(
                        base_token=self._config.base_token,
                        table_id=self._config.table_id,
                        updates={
                            record_id: {
                                self._config.fields.status: [
                                    self._config.fields.processing_status
                                ]
                            }
                        },
                    )

                result = self._processor.process(record)
                update = self._build_success_update(result)
                self._cli.batch_update(
                    base_token=self._config.base_token,
                    table_id=self._config.table_id,
                    updates={record_id: update},
                )
                report["processed"] += 1
                report["items"].append(
                    {
                        "record_id": record_id,
                        "status": "completed",
                        "model": result.model,
                        "response_id": result.response_id,
                        "output_chars": len(result.text),
                    }
                )
            except (ModelAdapterError, FeishuCliError, ValueError) as exc:
                report["failed"] += 1
                message = str(exc)[:2000]
                report["items"].append(
                    {
                        "record_id": record_id,
                        "status": "failed",
                        "error": message,
                    }
                )
                if self._config.fields.status and self._config.fields.failed_status:
                    self._write_failure(record_id, message)

        if report["failed"]:
            report["ok"] = False
        return report

    def watch(self, *, interval_seconds: int = 60, dry_run: bool = False) -> None:
        while True:
            report = self.run_once(dry_run=dry_run)
            print(json.dumps(report, ensure_ascii=False, flush=True))
            time.sleep(max(5, interval_seconds))

    def _is_candidate(self, record: Mapping[str, Any]) -> bool:
        record_id = str(record.get("record_id") or "")
        if self._config.record_ids and record_id not in self._config.record_ids:
            return False
        if not _cell_text(record.get(self._config.fields.input)).strip():
            return False
        status_field = self._config.fields.status
        if not status_field:
            return True
        statuses = _cell_values(record.get(status_field))
        if not statuses:
            return True
        return self._config.fields.pending_status in statuses

    def _build_success_update(self, result: ModelResult) -> dict[str, Any]:
        update: dict[str, Any] = {self._config.fields.output: result.text}
        fields = self._config.fields
        if fields.status:
            update[fields.status] = [fields.completed_status]
        if fields.error:
            update[fields.error] = ""
        if fields.processed_at:
            update[fields.processed_at] = datetime.now(SHANGHAI).strftime(
                "%Y-%m-%d %H:%M:%S"
            )
        return update

    def _write_failure(self, record_id: str, message: str) -> None:
        fields = self._config.fields
        update: dict[str, Any] = {}
        if fields.status and fields.failed_status:
            update[fields.status] = [fields.failed_status]
        if fields.error:
            update[fields.error] = message
        if not update:
            return
        try:
            self._cli.batch_update(
                base_token=self._config.base_token,
                table_id=self._config.table_id,
                updates={record_id: update},
            )
        except FeishuCliError:
            pass


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _cell_values(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        result: list[str] = []
        for item in value:
            if isinstance(item, str):
                result.append(item)
            elif isinstance(item, dict):
                name = item.get("name") or item.get("text")
                if isinstance(name, str):
                    result.append(name)
        return result
    if isinstance(value, dict):
        name = value.get("name") or value.get("text")
        return [str(name)] if name is not None else []
    return [str(value)]


def _cell_text(value: Any) -> str:
    return "\n".join(_cell_values(value)).strip()