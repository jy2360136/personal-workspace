from __future__ import annotations

import re
import uuid
from typing import Any

from .agent_jobs import format_feishu_datetime, now_beijing
from .config import AgentAppConfig
from .feishu_cli import LarkCli

THOUGHT_FIELDS = ["Thought ID", "标题", "内容", "类型", "来源平台", "状态", "AI整理", "Topic IDs", "Source IDs", "Question IDs", "Inbox", "Updated At"]
TOPIC_FIELDS = ["Topic ID", "主题名称", "类型", "描述", "状态", "Source IDs", "Note IDs", "Thought IDs", "Question IDs", "Evidence IDs", "Draft IDs", "Updated At"]
LINK_FIELDS = ["Link ID", "From Type", "From ID", "Relation", "To Type", "To ID", "Confidence"]


def _text(value: Any) -> str:
    if isinstance(value, list):
        return " ".join(_text(item) for item in value)
    if isinstance(value, dict):
        return str(value.get("text") or value.get("name") or value.get("value") or "").strip()
    return str(value or "").strip()


def _ids(value: Any) -> list[str]:
    return [item.strip() for item in re.split(r"[,，;\n]+", _text(value)) if item.strip()]


def _append_id(value: Any, item: str) -> str:
    values = _ids(value)
    if item and item not in values:
        values.append(item)
    return ", ".join(values)


class KnowledgeService:
    def __init__(self, config: AgentAppConfig, *, cli: LarkCli | None = None) -> None:
        self._config = config
        self._cli = cli or LarkCli()
        self._identity = config.bot.base_identity

    def record_thought(self, *, content: str, title: str = "", thought_type: str = "灵感", source_platform: str = "飞书", inbox_id: str = "", ai_summary: str = "") -> dict[str, Any]:
        thought_id = f"thought-{uuid.uuid4().hex[:12]}"
        payload = {
            "Thought ID": thought_id,
            "标题": title or content.strip().splitlines()[0][:80],
            "内容": content,
            "类型": thought_type,
            "来源平台": source_platform,
            "状态": "已整理" if ai_summary else "新记录",
            "AI整理": ai_summary,
            "Inbox": inbox_id,
            "Updated At": format_feishu_datetime(now_beijing()),
        }
        ids = self._cli.create_records(base_token=self._config.base_token, table_id=self._config.tables.thoughts, records=[payload], as_identity=self._identity)
        if not ids:
            raise RuntimeError("Thought record creation returned no record ID")
        if inbox_id:
            self._cli.batch_update(base_token=self._config.base_token, table_id=self._config.tables.inbox, updates={inbox_id: {"Thought ID": thought_id}}, as_identity=self._identity)
        return {"record_id": ids[0], "thought_id": thought_id, **payload}

    def promote_thought(self, thought_id: str, *, topic_name: str = "", topic_type: str = "研究主题") -> dict[str, Any]:
        thought = self._find_by_id(self._config.tables.thoughts, "Thought ID", thought_id)
        if not thought:
            raise ValueError(f"Thought not found: {thought_id}")
        name = topic_name.strip() or _text(thought.get("标题")) or _text(thought.get("内容"))[:40]
        topic = self._find_topic_by_name(name) or self.create_topic(name=name, topic_type=topic_type, description=_text(thought.get("内容")))
        topic_id = _text(topic.get("Topic ID"))
        now = format_feishu_datetime(now_beijing())
        self._cli.batch_update(base_token=self._config.base_token, table_id=self._config.tables.thoughts, updates={str(thought["record_id"]): {"状态": "已转选题", "Topic IDs": _append_id(thought.get("Topic IDs"), topic_id), "Updated At": now}}, as_identity=self._identity)
        self._cli.batch_update(base_token=self._config.base_token, table_id=self._config.tables.topics, updates={str(topic["record_id"]): {"Thought IDs": _append_id(topic.get("Thought IDs"), thought_id), "Updated At": now}}, as_identity=self._identity)
        self.link_records("thought", thought_id, "topic", topic_id, relation="supports", confidence=1.0)
        return {"thought_id": thought_id, "topic_id": _text(topic.get("主题名称")) or topic_id, "topic_business_id": topic_id, "topic_record_id": topic["record_id"]}

    def create_topic(self, *, name: str, topic_type: str = "研究主题", description: str = "", status: str = "探索中") -> dict[str, Any]:
        existing = self._find_topic_by_name(name)
        if existing:
            return existing
        payload = {"Topic ID": f"topic-{uuid.uuid4().hex[:12]}", "主题名称": name, "类型": topic_type, "描述": description, "状态": status, "Updated At": format_feishu_datetime(now_beijing())}
        ids = self._cli.create_records(base_token=self._config.base_token, table_id=self._config.tables.topics, records=[payload], as_identity=self._identity)
        if not ids:
            raise RuntimeError("Topic record creation returned no record ID")
        return {"record_id": ids[0], **payload}

    def attach_to_topic(self, *, record_type: str, record_id: str, topic_id: str, relation: str = "related_to") -> dict[str, Any]:
        spec = {
            "source": (self._config.tables.sources, "Source ID", "Topic IDs", "Source IDs"),
            "note": (self._config.tables.notes, "Note ID", "Topic IDs", "Note IDs"),
            "thought": (self._config.tables.thoughts, "Thought ID", "Topic IDs", "Thought IDs"),
            "question": (self._config.tables.questions, "Question ID", "Topic IDs", "Question IDs"),
            "evidence": (self._config.tables.evidence, "Evidence ID", "Topic ID", "Evidence IDs"),
            "draft": (self._config.tables.drafts, "Draft ID", "Topic ID", "Draft IDs"),
        }
        if record_type not in spec:
            raise ValueError(f"Unsupported record type: {record_type}")
        table, business_field, record_topic_field, topic_record_field = spec[record_type]
        record = self._find_by_id(table, business_field, record_id)
        topic = self._find_by_id(self._config.tables.topics, "Topic ID", topic_id)
        if not record or not topic:
            raise ValueError("Related record or topic not found")
        now = format_feishu_datetime(now_beijing())
        record_update: dict[str, Any] = {record_topic_field: _append_id(record.get(record_topic_field), topic_id)}
        if record_type in {"note", "thought", "question", "draft"}:
            record_update["Updated At"] = now
        self._cli.batch_update(base_token=self._config.base_token, table_id=table, updates={str(record["record_id"]): record_update}, as_identity=self._identity)
        self._cli.batch_update(base_token=self._config.base_token, table_id=self._config.tables.topics, updates={str(topic["record_id"]): {topic_record_field: _append_id(topic.get(topic_record_field), record_id), "Updated At": now}}, as_identity=self._identity)
        self.link_records(record_type, record_id, "topic", topic_id, relation=relation, confidence=1.0)
        return {"record_type": record_type, "record_id": record_id, "topic_id": topic_id}

    def link_records(self, from_type: str, from_id: str, to_type: str, to_id: str, *, relation: str, confidence: float = 1.0) -> str:
        for item in self._all(self._config.tables.knowledge_links):
            if all(_text(item.get(field)) == value for field, value in (("From Type", from_type), ("From ID", from_id), ("Relation", relation), ("To Type", to_type), ("To ID", to_id))):
                return _text(item.get("Link ID"))
        link_id = f"link-{uuid.uuid4().hex[:12]}"
        self._cli.create_records(base_token=self._config.base_token, table_id=self._config.tables.knowledge_links, records=[{"Link ID": link_id, "From Type": from_type, "From ID": from_id, "Relation": relation, "To Type": to_type, "To ID": to_id, "Confidence": confidence}], as_identity=self._identity)
        return link_id

    def get_topic_bundle(self, topic_id: str) -> dict[str, list[dict[str, Any]]]:
        specs = {"sources": (self._config.tables.sources, "Source ID", "source"), "notes": (self._config.tables.notes, "Note ID", "note"), "thoughts": (self._config.tables.thoughts, "Thought ID", "thought"), "questions": (self._config.tables.questions, "Question ID", "question"), "evidence": (self._config.tables.evidence, "Evidence ID", "evidence"), "drafts": (self._config.tables.drafts, "Draft ID", "draft")}
        links = self._all(self._config.tables.knowledge_links)
        result: dict[str, list[dict[str, Any]]] = {}
        for key, (table, id_field, record_type) in specs.items():
            ids = {_text(item.get("From ID")) for item in links if _text(item.get("From Type")) == record_type and _text(item.get("To Type")) == "topic" and _text(item.get("To ID")) == topic_id}
            ids.update({_text(item.get("To ID")) for item in links if _text(item.get("From Type")) == "topic" and _text(item.get("From ID")) == topic_id and _text(item.get("To Type")) == record_type})
            result[key] = [item for item in self._all(table) if _text(item.get(id_field)) in ids]
        return result

    def _find_topic_by_name(self, name: str) -> dict[str, Any] | None:
        return next((item for item in self._all(self._config.tables.topics) if _text(item.get("主题名称")) == name), None)

    def _find_by_id(self, table: str, id_field: str, record_id: str) -> dict[str, Any] | None:
        return next((item for item in self._all(table) if _text(item.get(id_field)) == record_id), None)

    def _all(self, table: str) -> list[dict[str, Any]]:
        return self._cli.list_records(base_token=self._config.base_token, table_id=table, fields=[], limit=2000, as_identity=self._identity)

