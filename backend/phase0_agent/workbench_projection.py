from __future__ import annotations

import re
import time
from datetime import datetime
from typing import Any

from .agent_jobs import SHANGHAI, format_feishu_datetime, now_beijing
from .config import AgentAppConfig
from .feishu_cli import LarkCli
from .keyword import extract_keywords, keyword_text, merge_keywords


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return " ".join(_text(item) for item in value).strip()
    if isinstance(value, dict):
        return str(value.get("text") or value.get("name") or value.get("value") or "").strip()
    return str(value).strip()


def _ids(value: Any) -> list[str]:
    return [item.strip() for item in re.split(r"[,，;\n]+", _text(value)) if item.strip()]


def _datetime(value: Any) -> str:
    if not value:
        return ""
    if isinstance(value, (int, float)):
        stamp = float(value) / (1000 if float(value) > 10_000_000_000 else 1)
        return format_feishu_datetime(datetime.fromtimestamp(stamp, tz=SHANGHAI))
    text = str(value).strip().replace("T", " ").replace("Z", "")
    return text[:19]


def _topic_graph(topics: list[dict[str, Any]]) -> tuple[dict[str, str], dict[str, int]]:
    parent_by_topic = {
        _text(row.get("Topic ID")): _text(row.get("Parent Topic ID"))
        for row in topics
        if _text(row.get("Topic ID"))
    }
    depth_cache: dict[str, int] = {}

    def depth(topic_id: str, visiting: set[str]) -> int:
        if topic_id in depth_cache:
            return depth_cache[topic_id]
        if topic_id in visiting:
            raise ValueError(f"Topic hierarchy contains a cycle at {topic_id}")
        parent_id = parent_by_topic.get(topic_id, "")
        if not parent_id:
            depth_cache[topic_id] = 0
            return 0
        if parent_id not in parent_by_topic:
            depth_cache[topic_id] = 1
            return 1
        result = 1 + depth(parent_id, visiting | {topic_id})
        depth_cache[topic_id] = result
        return result

    for topic_id in parent_by_topic:
        depth(topic_id, set())
    return parent_by_topic, depth_cache


def _descendant_ids(topic_id: str, children_by_parent: dict[str, list[str]]) -> list[str]:
    result: list[str] = []
    stack = list(children_by_parent.get(topic_id, []))
    while stack:
        child = stack.pop(0)
        if child in result:
            continue
        result.append(child)
        stack.extend(children_by_parent.get(child, []))
    return result


def _most_specific_topic_ids(topic_ids: list[str], parent_by_topic: dict[str, str]) -> list[str]:
    unique = list(dict.fromkeys(topic_id for topic_id in topic_ids if topic_id))
    if not unique:
        return []
    depth_cache: dict[str, int] = {}

    def depth(topic_id: str, visiting: set[str]) -> int:
        if topic_id in depth_cache:
            return depth_cache[topic_id]
        if topic_id in visiting:
            raise ValueError(f"Topic hierarchy contains a cycle at {topic_id}")
        parent_id = parent_by_topic.get(topic_id, "")
        value = 0 if not parent_id else 1 + depth(parent_id, visiting | {topic_id})
        depth_cache[topic_id] = value
        return value

    ranked = [(depth(topic_id, set()), topic_id) for topic_id in unique]
    deepest = max(value for value, _ in ranked)
    return [topic_id for value, topic_id in ranked if value == deepest]


def _clean_video_title(value: str) -> str:
    title = value.strip()
    bracket = re.search(r"[【\[]([^】\]]+)[】\]]", title)
    if bracket:
        title = bracket.group(1).strip()
    title = re.sub(r"[-_ ]*哔哩哔哩.*$", "", title, flags=re.IGNORECASE)
    title = re.sub(r"https?://\S+", "", title).strip()
    title = title.strip(" -_")
    if title.startswith("视频学习"):
        return ""
    return title


class WorkbenchProjectionService:
    def __init__(self, config: AgentAppConfig, *, cli: LarkCli | None = None) -> None:
        self._config = config
        self._cli = cli or LarkCli()
        self._identity = "user"

    def rebuild_all(self) -> dict[str, Any]:
        # The review-first collection is the live 知识卡片 table. Legacy inbox and
        # keyword projection tables are intentionally not rebuilt.
        topic_count = self.rebuild_topics()
        time.sleep(1)
        item_count = self.rebuild_topic_items()
        draft_count = self.rebuild_drafts()
        return {"ok": True, "inbox": None, "keywords": None, "topics": topic_count, "topic_items": item_count, "drafts": draft_count}

    def rebuild_inbox(self) -> int:
        inbox = self._all(self._config.tables.inbox)
        jobs = self._all(self._config.tables.jobs)
        sources = self._all(self._config.tables.sources)
        thoughts = self._all(self._config.tables.thoughts)
        job_map = {_text(row.get("Job ID")): row for row in jobs}
        source_by_job = {_text(row.get("Job ID")): row for row in sources if _text(row.get("Job ID"))}
        thought_map = {_text(row.get("Thought ID")): row for row in thoughts if _text(row.get("Thought ID"))}
        records: list[dict[str, Any]] = []
        for row in inbox:
            raw_type = _text(row.get("输入类型"))
            input_type = "视频" if raw_type == "视频链接" else "文章" if raw_type == "文章链接" else "灵感"
            job_id = _text(row.get("处理任务"))
            job = job_map.get(job_id, {})
            source = source_by_job.get(job_id, {})
            thought = thought_map.get(_text(row.get("Thought ID")), {})
            title = _text(source.get("标题")) or _text(row.get("标题"))
            if input_type == "视频":
                title = _text(source.get("标题")) or _clean_video_title(_text(row.get("原始输入"))) or _clean_video_title(title) or "视频待处理"
            elif input_type == "文章":
                title = _text(source.get("标题")) or _text(row.get("标题")) or _text(row.get("原始输入"))
            else:
                title = _text(row.get("原始输入")) or _text(row.get("标题"))
            status = self._inbox_status(row, job, input_type)
            processing_result = _text(row.get("处理结果"))
            summary = _text(source.get("摘要")) or processing_result or _text(thought.get("AI整理"))
            keyword_source = f"{title}\n{summary}\n{_text(row.get('原始输入'))}"
            existing_keywords = self._keywords_from_text(processing_result)
            keywords = existing_keywords or extract_keywords(keyword_source, limit=10)
            records.append({
                "输入类型": input_type,
                "原始输入": title[:500],
                "来源平台": _text(row.get("来源平台")) or "飞书",
                "状态": status,
                "关键词": keyword_text(keywords),
                "内容摘要": summary[:8000],
                "来源链接": _text(source.get("原始链接")) or _text(row.get("备注")),
                "源记录ID": _text(row.get("record_id")),
                "处理任务": job_id,
                "创建时间": _datetime(row.get("创建时间")),
            })
        return self._replace(self._config.tables.workbench_inbox, records)

    def rebuild_keyword_stats(self) -> int:
        inbox = self._all(self._config.tables.workbench_inbox)
        existing = {_text(row.get("关键词")): row for row in self._all(self._config.tables.keyword_stats)}
        counts: dict[str, int] = {}
        latest: dict[str, str] = {}
        representative: dict[str, str] = {}
        for row in inbox:
            for keyword in merge_keywords(_ids(row.get("关键词"))):
                counts[keyword] = counts.get(keyword, 0) + 1
                latest[keyword] = max(latest.get(keyword, ""), _datetime(row.get("创建时间")))
                representative.setdefault(keyword, _text(row.get("原始输入"))[:300])
        records = []
        for keyword, count in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
            previous = existing.get(keyword, {})
            records.append({
                "关键词": keyword,
                "频次": count,
                "最近出现": latest.get(keyword, ""),
                "代表记录": representative.get(keyword, ""),
                "转为主题": _text(previous.get("转为主题")) or "否",
                "Topic ID": _text(previous.get("Topic ID")),
            })
        return self._replace(self._config.tables.keyword_stats, records)

    def rebuild_topics(self) -> int:
        topics = self._all(self._config.tables.topics)
        topic_by_id = {
            _text(row.get("Topic ID")): row
            for row in topics
            if _text(row.get("Topic ID"))
        }
        topic_names = {
            topic_id: _text(row.get("主题名称")) for topic_id, row in topic_by_id.items()
        }
        parent_by_topic, depth_by_topic = _topic_graph(topics)
        children_by_parent: dict[str, list[str]] = {}
        for topic_id, parent_id in parent_by_topic.items():
            if parent_id:
                children_by_parent.setdefault(parent_id, []).append(topic_id)

        direct_ids: dict[str, dict[str, set[str]]] = {
            topic_id: {
                "灵感": set(_ids(row.get("Thought IDs"))),
                "笔记": set(_ids(row.get("Note IDs"))),
                "问题": set(_ids(row.get("Question IDs"))),
                "证据": set(_ids(row.get("Evidence IDs"))),
                "稿件": set(_ids(row.get("Draft IDs"))),
            }
            for topic_id, row in topic_by_id.items()
        }
        entity_specs = [
            ("灵感", self._config.tables.thoughts, "Thought ID"),
            ("笔记", self._config.tables.notes, "Note ID"),
            ("问题", self._config.tables.questions, "Question ID"),
            ("证据", self._config.tables.evidence, "Evidence ID"),
            ("稿件", self._config.tables.drafts, "Draft ID"),
        ]
        for kind, table, id_field in entity_specs:
            for entity in self._all(table):
                for topic_id in _ids(entity.get("Topic IDs")) or _ids(entity.get("Topic ID")):
                    if topic_id in direct_ids:
                        entity_id = _text(entity.get(id_field))
                        if entity_id:
                            direct_ids[topic_id][kind].add(entity_id)

        records = []
        for topic_id, row in topic_by_id.items():
            status = _text(row.get("状态"))
            topic_scope = [topic_id, *_descendant_ids(topic_id, children_by_parent)]
            aggregated = {
                kind: set().union(*(direct_ids.get(item_id, {}).get(kind, set()) for item_id in topic_scope))
                for kind in ("灵感", "笔记", "问题", "证据", "稿件")
            }
            next_action = _text(row.get("下一步")) or {
                "探索中": "确认是否成题",
                "研究中": "补充证据",
                "待创作": "开始创作",
                "创作中": "审阅稿件",
                "已完成": "无需处理",
                "归档": "无需处理",
            }.get(status, "确认是否成题")
            parent_id = parent_by_topic.get(topic_id, "")
            records.append({
                "主题名称": _text(row.get("主题名称")),
                "父主题": topic_names.get(parent_id, ""),
                "层级": depth_by_topic.get(topic_id, 0),
                "子主题数": len(children_by_parent.get(topic_id, [])),
                "类型": _text(row.get("类型")) or "学习主题",
                "状态": status or "探索中",
                "下一步": next_action,
                "描述": _text(row.get("描述")),
                "灵感数": len(aggregated["灵感"]),
                "笔记数": len(aggregated["笔记"]),
                "直接笔记数": len(direct_ids[topic_id]["笔记"]),
                "问题数": len(aggregated["问题"]),
                "证据数": len(aggregated["证据"]),
                "稿件数": len(aggregated["稿件"]),
                "更新时间": _datetime(row.get("Updated At")),
                "Topic ID": topic_id,
            })
        return self._replace(self._config.tables.workbench_topics, records)

    def rebuild_topic_items(self) -> int:
        topics = self._all(self._config.tables.topics)
        topic_names = {_text(row.get("Topic ID")): _text(row.get("主题名称")) for row in topics}
        topic_meta = {_text(row.get("Topic ID")): row for row in topics}
        parent_by_topic, depth_by_topic = _topic_graph(topics)
        records: list[dict[str, Any]] = []
        specs = [
            ("灵感", self._config.tables.thoughts, "Thought ID", "标题", "内容", "AI整理", "状态", "来源平台", "Updated At"),
            ("资料", self._config.tables.sources, "Source ID", "标题", "摘要", "摘要", "内容状态", "平台", "收集日期"),
            ("笔记", self._config.tables.notes, "Note ID", "标题", "内容", "内容", "Status", "来源 URL", "Updated At"),
            ("问题", self._config.tables.questions, "Question ID", "问题", "原因", "研究结论", "状态", "来源类型", "Updated At"),
            ("证据", self._config.tables.evidence, "Evidence ID", "标题", "内容摘要", "内容摘要", "可信度", "原始来源", "Created At"),
            ("稿件", self._config.tables.drafts, "Draft ID", "标题", "大纲", "大纲", "状态", "内容文档", "Updated At"),
        ]
        for item_type, table, id_field, title_field, summary_field, detail_field, status_field, source_field, updated_field in specs:
            for row in self._all(table):
                topic_ids = _ids(row.get("Topic IDs")) or _ids(row.get("Topic ID"))
                for topic_id in _most_specific_topic_ids(topic_ids, parent_by_topic):
                    title = _text(row.get(title_field)) or _text(row.get(id_field))
                    summary = _text(row.get(summary_field)) or _text(row.get(detail_field))
                    records.append({
                        "标题": title[:500],
                        "主题名称": topic_names.get(topic_id, topic_id),
                        "父主题": topic_names.get(parent_by_topic.get(topic_id, ""), ""),
                        "层级": depth_by_topic.get(topic_id, 0),
                        "主题类型": _text(topic_meta.get(topic_id, {}).get("类型")) or "学习主题",
                        "主题状态": _text(topic_meta.get(topic_id, {}).get("状态")) or "探索中",
                        "下一步": _text(topic_meta.get(topic_id, {}).get("下一步")) or "确认是否成题",
                        "子项类型": item_type,
                        "摘要": summary[:8000],
                        "状态": _text(row.get(status_field)),
                        "来源": _text(row.get(source_field)),
                        "相关编号": _text(row.get(id_field)),
                        "更新时间": _datetime(row.get(updated_field)),
                        "Topic ID": topic_id,
                    })
        return self._replace(self._config.tables.workbench_topic_items, records)

    def rebuild_drafts(self) -> int:
        topics = {_text(row.get("Topic ID")): _text(row.get("主题名称")) for row in self._all(self._config.tables.topics)}
        records = []
        for row in self._all(self._config.tables.drafts):
            status = _text(row.get("状态"))
            next_action = {"构思": "确认大纲", "提纲": "生成初稿", "初稿": "审阅初稿", "修改中": "修改稿件", "完成": "制作视频", "发布": "无需处理"}.get(status, "确认大纲")
            records.append({
                "稿件标题": _text(row.get("标题")) or _text(row.get("Draft ID")),
                "内容类型": _text(row.get("内容类型")) or "其他",
                "状态": status or "构思",
                "主题名称": topics.get(_text(row.get("Topic ID")), ""),
                "证据数": len(_ids(row.get("Evidence IDs"))),
                "内容文档": _text(row.get("内容文档")),
                "下一步": next_action,
                "更新时间": _datetime(row.get("Updated At")),
                "Draft ID": _text(row.get("Draft ID")),
            })
        return self._replace(self._config.tables.workbench_drafts, records)

    def _inbox_status(self, row: dict[str, Any], job: dict[str, Any], input_type: str) -> str:
        job_status = _text(job.get("Status"))
        if job_status in {"pending", "retry_pending"}:
            return "待处理"
        if job_status in {"claimed", "processing"}:
            return "处理中"
        if job_status == "failed":
            return "失败"
        if job_status == "completed":
            return "已完成"
        if input_type == "灵感" and (_text(row.get("处理结果")) or _text(row.get("Thought ID"))):
            return "已完成"
        return "待处理" if input_type in {"视频", "文章"} else "已完成"

    @staticmethod
    def _keywords_from_text(text: str) -> list[str]:
        match = re.search(r"关键词[：:]\s*(.+)", text or "")
        if not match:
            return []
        return merge_keywords(re.split(r"[,，、;；\n]+", match.group(1)))

    def _replace(self, table: str, records: list[dict[str, Any]]) -> int:
        existing = self._all(table)
        if existing:
            self._delete_records(table, [str(row["record_id"]) for row in existing])
        for start in range(0, len(records), 100):
            chunk = records[start:start + 100]
            if chunk:
                self._cli.create_records(base_token=self._config.base_token, table_id=table, records=chunk, as_identity=self._identity)
        return len(records)

    def _delete_records(self, table: str, record_ids: list[str]) -> None:
        for start in range(0, len(record_ids), 100):
            chunk = record_ids[start:start + 100]
            if not chunk:
                continue
            args = ["base", "+record-delete", "--base-token", self._config.base_token, "--table-id", table, "--as", self._identity, "--yes"]
            for record_id in chunk:
                args.extend(["--record-id", record_id])
            self._cli.run_json(args)

    def _all(self, table: str) -> list[dict[str, Any]]:
        return self._cli.list_records(base_token=self._config.base_token, table_id=table, fields=[], limit=2000, as_identity=self._identity)
