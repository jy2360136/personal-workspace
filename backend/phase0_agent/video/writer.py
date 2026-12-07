from __future__ import annotations

import re
from typing import Any

from ..config import AgentAppConfig
from ..feishu_cli import LarkCli
from ..knowledge_cards import KnowledgeCardService
from .models import Transcript, VideoAnalysis, VideoMetadata, format_timestamp


class FeishuVideoWriter:
    SOURCE_FIELDS = ["Source ID", "标题", "来源类型", "原始链接", "平台", "作者", "时长", "内容状态", "学习档案", "摘要", "Job ID", "Card IDs", "Inbox ID"]

    def __init__(self, config: AgentAppConfig, cli: LarkCli | None = None) -> None:
        self._config = config
        self._cli = cli or LarkCli()

    def create_study_document(self, *, metadata: VideoMetadata, transcript_markdown: str, analysis_markdown: str) -> str:
        content = analysis_markdown.rstrip() + "\n\n---\n\n# 完整字幕\n\n" + transcript_markdown.rstrip() + "\n"
        document = self._cli.create_document(title=f"学习档案 - {metadata.title}", content=content)
        return str(document.get("url") or "")

    def write(
        self,
        *,
        metadata: VideoMetadata,
        transcript: Transcript,
        analysis: VideoAnalysis,
        transcript_markdown: str,
        analysis_markdown: str,
        job_id: str,
        inbox_id: str = "",
        study_document: str | None = None,
    ) -> dict[str, Any]:
        del transcript
        study_url = study_document or self.create_study_document(
            metadata=metadata,
            transcript_markdown=transcript_markdown,
            analysis_markdown=analysis_markdown,
        )
        source_id = _source_id(metadata)
        source_payload = {
            "Source ID": source_id,
            "标题": metadata.title,
            "来源类型": ["视频"],
            "原始链接": metadata.url,
            "平台": metadata.platform,
            "作者": metadata.uploader,
            "时长": format_timestamp(metadata.duration),
            "内容状态": ["已完成"],
            "学习档案": study_url,
            "摘要": analysis.one_sentence_summary,
            "Job ID": job_id,
            "Inbox ID": inbox_id,
        }
        existing_sources = self._cli.list_records(base_token=self._config.base_token, table_id=self._config.tables.sources, fields=self.SOURCE_FIELDS, limit=2000)
        source_record = next((item for item in existing_sources if _cell_text(item.get("原始链接")) == metadata.url), None)
        if source_record:
            source_record_id = str(source_record["record_id"])
            self._cli.batch_update(base_token=self._config.base_token, table_id=self._config.tables.sources, updates={source_record_id: source_payload})
        else:
            ids = self._cli.create_records(base_token=self._config.base_token, table_id=self._config.tables.sources, records=[source_payload])
            if not ids:
                raise RuntimeError("Source record creation returned no record ID")
            source_record_id = ids[0]

        card_service = KnowledgeCardService(self._config, cli=self._cli)
        if not inbox_id and source_record:
            inbox_id = _cell_text(source_record.get("Inbox ID"))
        card_ids = card_service.create_video_cards(
            source_id=source_id,
            source_title=metadata.title,
            source_url=metadata.url,
            inbox_id=inbox_id,
            job_id=job_id,
            analysis=analysis,
        )

        self._cli.batch_update(
            base_token=self._config.base_token,
            table_id=self._config.tables.sources,
            updates={source_record_id: {"Card IDs": ", ".join(card_ids)}},
        )
        return {
            "source_id": source_id,
            "study_document": study_url,
            "transcript_document": study_url,
            "analysis_document": study_url,
            "cards_created": len(card_ids),
            "card_ids": card_ids,
        }

    def _job_ids(self, table_id: str, fields: list[str]) -> set[str]:
        records = self._cli.list_records(base_token=self._config.base_token, table_id=table_id, fields=fields, limit=2000)
        return {_cell_text(item.get("Job ID")) for item in records if _cell_text(item.get("Job ID"))}


def _knowledge_point_text(point: dict[str, Any]) -> str:
    parts = []
    for key, label in (("definition", "定义"), ("method", "方法"), ("example", "案例")):
        if point.get(key):
            parts.append(f"{label}：{point[key]}")
    takeaways = point.get("takeaways")
    if isinstance(takeaways, list):
        parts.extend(f"可迁移经验：{item}" for item in takeaways if str(item).strip())
    return "\n".join(parts)


def _source_id(metadata: VideoMetadata) -> str:
    raw = f"{metadata.platform}-{metadata.video_id or metadata.url}"
    return re.sub(r"[^A-Za-z0-9._:-]+", "-", raw)[:100]


def _cell_text(value: Any) -> str:
    if isinstance(value, list):
        return "".join(_cell_text(item) for item in value)
    if isinstance(value, dict):
        return str(value.get("text") or value.get("name") or value.get("value") or "")
    return str(value or "").strip()

