from __future__ import annotations

import re
from typing import Any

from .agent_jobs import format_feishu_datetime, now_beijing
from .config import AgentAppConfig
from .feishu_cli import LarkCli

CARD_FIELDS = [
    "Card ID",
    "来源标题",
    "来源类型",
    "来源链接",
    "Source ID",
    "Inbox ID",
    "Job ID",
    "卡片类型",
    "标题",
    "AI 答案",
    "原文摘录",
    "来源定位",
    "问题来源",
    "答案依据",
    "优先级",
    "审核状态",
    "成题状态",
    "Topic ID",
    "标签",
    "Created At",
    "Updated At",
]


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return " ".join(part for item in value if (part := _text(item)))
    if isinstance(value, dict):
        return str(value.get("text") or value.get("name") or value.get("value") or "").strip()
    return str(value).strip()


def knowledge_point_text(point: dict[str, Any]) -> str:
    parts: list[str] = []
    for key, label in (("definition", "定义"), ("method", "方法"), ("example", "案例")):
        if point.get(key):
            parts.append(f"{label}：{point[key]}")
    takeaways = point.get("takeaways")
    if isinstance(takeaways, list):
        parts.extend(f"可迁移经验：{item}" for item in takeaways if _text(item))
    return "\n".join(parts)


class KnowledgeCardService:
    def __init__(self, config: AgentAppConfig, *, cli: LarkCli | None = None) -> None:
        self._config = config
        self._cli = cli or LarkCli()

    def create_video_cards(self, *, source_id: str, source_title: str, source_url: str, inbox_id: str, job_id: str, analysis: Any) -> list[str]:
        existing = self._existing_job_ids()
        if job_id and job_id in existing:
            return []
        now = format_feishu_datetime(now_beijing())
        cards: list[dict[str, Any]] = []
        points = list(getattr(analysis, "knowledge_points", []) or [])[:30]
        questions = list(getattr(analysis, "research_questions", []) or [])[:30]
        for point in points:
            cards.append({
                "Card ID": f"{source_id}-C{len(cards) + 1}",
                "来源标题": source_title,
                "来源类型": ["视频"],
                "来源链接": source_url,
                "Source ID": source_id,
                "Inbox ID": inbox_id,
                "Job ID": job_id,
                "卡片类型": ["要点"],
                "标题": _text(point.get("concept"))[:200] or "视频要点",
                "AI 答案": knowledge_point_text(point),
                "原文摘录": _text(point.get("excerpt")),
                "来源定位": _text(point.get("source_timestamps")),
                "问题来源": ["不适用"],
                "答案依据": ["归纳"],
                "优先级": ["P2"],
                "审核状态": ["待审核"],
                "成题状态": ["未成题"],
                "标签": ", ".join(_text(tag) for tag in getattr(analysis, "tags", [])),
                "Created At": now,
                "Updated At": now,
            })
        for item in questions:
            origin = _text(item.get("origin"))
            answer = _text(item.get("ai_answer") or item.get("answer"))
            cards.append({
                "Card ID": f"{source_id}-C{len(cards) + 1}",
                "来源标题": source_title,
                "来源类型": ["视频"],
                "来源链接": source_url,
                "Source ID": source_id,
                "Inbox ID": inbox_id,
                "Job ID": job_id,
                "卡片类型": ["问题"],
                "标题": _text(item.get("question"))[:500] or "待研究问题",
                "AI 答案": answer or "暂无确定答案",
                "原文摘录": _text(item.get("excerpt") or item.get("reason")),
                "来源定位": _text(item.get("source_timestamps")),
                "问题来源": ["视频原文" if origin == "video_explicit" else "AI延伸"],
                "答案依据": [self._normalize_basis(item.get("answer_basis"), origin)],
                "优先级": [_text(item.get("priority")) or "P2"],
                "审核状态": ["待审核"],
                "成题状态": ["未成题"],
                "标签": ", ".join(_text(tag) for tag in getattr(analysis, "tags", [])),
                "Created At": now,
                "Updated At": now,
            })
        self._create(cards)
        return [item["Card ID"] for item in cards]

    def create_article_cards(self, *, source_id: str, source_title: str, source_url: str, inbox_id: str, job_id: str, analysis: dict[str, Any], tags: list[str]) -> list[str]:
        existing = self._existing_job_ids()
        if job_id and job_id in existing:
            return []
        now = format_feishu_datetime(now_beijing())
        cards: list[dict[str, Any]] = []
        for item in analysis.get("insights", [])[:30]:
            cards.append({
                "Card ID": f"{source_id}-C{len(cards) + 1}",
                "来源标题": source_title,
                "来源类型": ["文章"],
                "来源链接": source_url,
                "Source ID": source_id,
                "Inbox ID": inbox_id,
                "Job ID": job_id,
                "卡片类型": ["要点"],
                "标题": _text(item.get("title"))[:200] or "文章要点",
                "AI 答案": _text(item.get("content")),
                "原文摘录": _text(item.get("excerpt")),
                "来源定位": _text(item.get("source_location")),
                "问题来源": ["不适用"],
                "答案依据": [_text(item.get("answer_basis")) or "归纳"],
                "优先级": ["P2"],
                "审核状态": ["待审核"],
                "成题状态": ["未成题"],
                "标签": ", ".join(tags),
                "Created At": now,
                "Updated At": now,
            })
        for item in analysis.get("questions", [])[:30]:
            cards.append({
                "Card ID": f"{source_id}-C{len(cards) + 1}",
                "来源标题": source_title,
                "来源类型": ["文章"],
                "来源链接": source_url,
                "Source ID": source_id,
                "Inbox ID": inbox_id,
                "Job ID": job_id,
                "卡片类型": ["问题"],
                "标题": _text(item.get("question"))[:500] or "待研究问题",
                "AI 答案": _text(item.get("ai_answer") or item.get("answer")) or "暂无确定答案",
                "原文摘录": _text(item.get("excerpt") or item.get("reason")),
                "来源定位": _text(item.get("source_location")),
                "问题来源": ["文章原文" if _text(item.get("origin")) == "article_explicit" else "AI延伸"],
                "答案依据": [self._normalize_basis(item.get("answer_basis"), _text(item.get("origin")))],
                "优先级": [_text(item.get("priority")) or "P2"],
                "审核状态": ["待审核"],
                "成题状态": ["未成题"],
                "标签": ", ".join(tags),
                "Created At": now,
                "Updated At": now,
            })
        self._create(cards)
        return [item["Card ID"] for item in cards]

    def create_idea_card(self, *, title: str, content: str, inbox_id: str, ai_summary: str = "") -> list[str]:
        now = format_feishu_datetime(now_beijing())
        card = {
            "Card ID": f"idea-{re.sub(r'[^A-Za-z0-9]+', '', inbox_id) or now.replace(' ', '').replace(':', '')}",
            "来源标题": title[:200] or "飞书灵感",
            "来源类型": ["灵感"],
            "来源链接": "",
            "Source ID": "",
            "Inbox ID": inbox_id,
            "Job ID": "",
            "卡片类型": ["要点"],
            "标题": title[:200] or "灵感要点",
            "AI 答案": ai_summary or content,
            "原文摘录": content,
            "来源定位": "飞书机器人原始消息",
            "问题来源": ["不适用"],
            "答案依据": ["原文"],
            "优先级": ["P2"],
            "审核状态": ["待审核"],
            "成题状态": ["未成题"],
            "标签": "",
            "Created At": now,
            "Updated At": now,
        }
        self._create([card])
        return [card["Card ID"]]

    def _create(self, cards: list[dict[str, Any]]) -> list[str]:
        if not cards:
            return []
        return self._cli.create_records(base_token=self._config.base_token, table_id=self._config.tables.knowledge_cards, records=cards)

    def _existing_job_ids(self) -> set[str]:
        rows = self._cli.list_records(base_token=self._config.base_token, table_id=self._config.tables.knowledge_cards, fields=["Job ID"], limit=2000)
        return {_text(row.get("Job ID")) for row in rows if _text(row.get("Job ID"))}

    @staticmethod
    def _normalize_basis(value: Any, origin: str) -> str:
        raw = _text(value)
        if raw in {"原文", "归纳", "AI推测", "无结论"}:
            return raw
        return "归纳" if origin in {"video_explicit", "article_explicit"} else "AI推测"
