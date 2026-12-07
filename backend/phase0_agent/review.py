from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta
from typing import Any

from .adapter import ModelAdapter
from .agent_jobs import SHANGHAI, format_feishu_datetime, now_beijing
from .agent_runner import ExecutionContext, ExecutionResult, JobExecutor
from .config import AgentAppConfig
from .feishu_cli import LarkCli
from .knowledge import KnowledgeService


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


def _datetime(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        stamp = float(value)
        if stamp > 10_000_000_000:
            stamp /= 1000
        return datetime.fromtimestamp(stamp, tz=SHANGHAI)
    text = str(value).strip()
    if text.isdigit():
        return _datetime(int(text))
    try:
        result = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return result.replace(tzinfo=SHANGHAI) if result.tzinfo is None else result.astimezone(SHANGHAI)
    except ValueError:
        pass
    for pattern in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y/%m/%d %H:%M", "%Y/%m/%d"):
        try:
            return datetime.strptime(text, pattern).replace(tzinfo=SHANGHAI)
        except ValueError:
            continue
    return None


class ReviewService:
    def __init__(self, config: AgentAppConfig, adapter: ModelAdapter, *, cli: LarkCli | None = None) -> None:
        self._config = config
        self._adapter = adapter
        self._cli = cli or LarkCli()
        self._knowledge = KnowledgeService(config, cli=self._cli)

    def generate_report(self, kind: str = "weekly", *, limit: int = 20) -> dict[str, Any]:
        normalized = "monthly" if kind in {"monthly", "month", "月报"} else "weekly"
        end = now_beijing()
        start = end - timedelta(days=30 if normalized == "monthly" else 7)
        notes = self._all(self._config.tables.notes)
        thoughts = self._all(self._config.tables.thoughts)
        topics = self._all(self._config.tables.topics)
        questions = self._all(self._config.tables.questions)
        evidence = self._all(self._config.tables.evidence)
        drafts = self._all(self._config.tables.drafts)
        period_notes = [row for row in notes if self._in_period(row, start, end)]
        period_thoughts = [row for row in thoughts if self._in_period(row, start, end)]
        period_topics = [row for row in topics if self._in_period(row, start, end)]
        open_questions = [row for row in questions if _text(row.get("状态")) in {"待研究", "研究中", ""}]
        context = "\n".join([
            f"新增笔记：{len(period_notes)}；新增灵感：{len(period_thoughts)}；涉及主题：{len(period_topics)}",
            f"当前待研究问题：{len(open_questions)}；Evidence：{len(evidence)}；Drafts：{len(drafts)}",
            "笔记：" + "；".join(f"{_text(row.get('标题'))}：{_text(row.get('内容'))[:500]}" for row in period_notes[:limit]),
            "灵感：" + "；".join(f"{_text(row.get('标题'))}：{_text(row.get('内容'))[:400]}" for row in period_thoughts[:limit]),
            "主题：" + "；".join(f"{_text(row.get('主题名称'))}（{_text(row.get('状态'))}）" for row in period_topics[:limit]),
            "待研究：" + "；".join(_text(row.get("问题")) for row in open_questions[:limit]),
        ])
        label = "月报" if normalized == "monthly" else "周报"
        prompt = f"""生成一份中文个人知识{label}，只输出 Markdown。\n统计周期：{format_feishu_datetime(start)} 至 {format_feishu_datetime(end)}\n数据：\n{context}\n要求：包含本周期概览、主要主题、新增认知、仍待验证的问题、知识缺口、下周期行动建议；事实必须来自给定数据，不编造数量或结论。"""
        generated = self._adapter.generate_text(prompt, instructions="你是个人知识管理复盘助手，严格基于给定数据。", max_output_tokens=8192).text.strip()
        content = generated or self._fallback_report(label, start, end, period_notes, period_thoughts, open_questions)
        document = self._cli.create_document(title=f"个人知识{label} - {end:%Y-%m-%d}", content=content)
        url = _text(document.get("url"))
        review_id = f"review-{uuid.uuid4().hex[:12]}"
        now = format_feishu_datetime(end)
        self._cli.create_records(base_token=self._config.base_token, table_id=self._config.tables.reviews, records=[{"Review ID": review_id, "标题": f"个人知识{label} - {end:%Y-%m-%d}", "类型": label, "范围开始": format_feishu_datetime(start), "范围结束": now, "状态": "已完成", "摘要": content[:8000], "报告文档": url, "Updated At": now}], as_identity=self._config.bot.base_identity)
        return {"ok": True, "review_id": review_id, "type": label, "document": url, "summary": content[:1200], "period": {"start": format_feishu_datetime(start), "end": now}}

    def knowledge_gaps(self, *, limit: int = 10, priority: str = "P1") -> dict[str, Any]:
        topics = self._all(self._config.tables.topics)
        questions = self._all(self._config.tables.questions)
        notes = self._all(self._config.tables.notes)
        open_questions = [row for row in questions if _text(row.get("状态")) in {"待研究", "研究中", ""}]
        thin_topics = [row for row in topics if not _text(row.get("Evidence IDs")) and _text(row.get("状态")) not in {"归档", "已完成"}]
        unlinked_notes = [row for row in notes if not _text(row.get("Topic IDs"))]
        context = "\n".join([
            f"开放问题：{len(open_questions)}；证据不足主题：{len(thin_topics)}；未归类笔记：{len(unlinked_notes)}",
            "开放问题：" + "；".join(_text(row.get("问题")) for row in open_questions[:limit]),
            "证据不足主题：" + "；".join(_text(row.get("主题名称")) for row in thin_topics[:limit]),
            "未归类笔记：" + "；".join(_text(row.get("标题")) for row in unlinked_notes[:limit]),
        ])
        prompt = f"""分析个人知识库缺口，只输出 Markdown。\n{context}\n要求：列出最值得补的 3-{max(3, min(limit, 10))} 个研究问题，每个包含问题、原因、建议资料类型、优先级；不要把已有确切答案的问题重复列为缺口。"""
        analysis = self._adapter.generate_text(prompt, instructions="你是知识管理研究助手，只基于给定数据。", max_output_tokens=8192).text.strip()
        existing = {_text(row.get("问题")) for row in questions}
        topic_by_name = {_text(row.get("主题名称")): _text(row.get("Topic ID")) for row in topics}
        candidates: list[tuple[str, str, str]] = []
        for topic in thin_topics:
            name = _text(topic.get("主题名称"))
            if name:
                candidates.append((f"补齐「{name}」的关键证据与反方观点", f"主题「{name}」目前缺少 Evidence 或关联研究结论。", _text(topic.get("Topic ID"))))
        for note in unlinked_notes:
            name = _text(note.get("标题"))
            if name:
                candidates.append((f"「{name}」可以归入或发展成什么主题？", "这条笔记尚未关联主题，可能意味着知识结构存在断点。", topic_by_name.get(name, "")))
        if not candidates:
            candidates.extend((_text(row.get("问题")), "该问题仍处于开放状态，需要继续研究。", "") for row in open_questions if _text(row.get("问题")))
        created: list[dict[str, str]] = []
        for question_text, reason, topic_id in candidates:
            if len(created) >= max(1, min(limit, 20)) or question_text in existing:
                continue
            question_id = f"question-{uuid.uuid4().hex[:12]}"
            self._cli.create_records(base_token=self._config.base_token, table_id=self._config.tables.questions, records=[{"Question ID": question_id, "问题": question_text, "原因": reason, "优先级": priority if priority in {"P0", "P1", "P2", "P3"} else "P1", "状态": "待研究", "Updated At": format_feishu_datetime(now_beijing())}], as_identity=self._config.bot.base_identity)
            if topic_id:
                self._knowledge.attach_to_topic(record_type="question", record_id=question_id, topic_id=topic_id, relation="researches")
            created.append({"question_id": question_id, "question": question_text, "topic_id": topic_id})
            existing.add(question_text)
        summary = analysis or self._fallback_gaps(open_questions, thin_topics, unlinked_notes, created)
        document = self._cli.create_document(title=f"知识缺口分析 - {now_beijing():%Y-%m-%d}", content=summary)
        url = _text(document.get("url"))
        self._create_review_record(title="知识缺口分析", review_type="专题复盘", summary=summary, document_url=url)
        return {"ok": True, "document": url, "summary": summary[:1200], "created_questions": created, "counts": {"open_questions": len(open_questions), "thin_topics": len(thin_topics), "unlinked_notes": len(unlinked_notes)}}
    def suggest_topics(self, *, limit: int = 10) -> dict[str, Any]:
        thoughts = self._all(self._config.tables.thoughts)
        notes = self._all(self._config.tables.notes)
        candidates = [("thought", row) for row in thoughts if not _text(row.get("Topic IDs"))] + [("note", row) for row in notes if not _text(row.get("Topic IDs"))]
        existing_names = {_text(row.get("主题名称")) for row in self._all(self._config.tables.topics)}
        created: list[dict[str, str]] = []
        for record_type, row in candidates:
            name = _text(row.get("标题") or row.get("主题名称"))[:100]
            if not name or name in existing_names:
                continue
            topic = self._knowledge.create_topic(name=name, topic_type="学习主题", description=_text(row.get("AI整理") or row.get("内容")), status="探索中")
            existing_names.add(name)
            business_id = _text(row.get("Thought ID") if record_type == "thought" else row.get("Note ID"))
            if business_id:
                self._knowledge.attach_to_topic(record_type=record_type, record_id=business_id, topic_id=_text(topic.get("Topic ID")), relation="supports")
            created.append({"topic_id": _text(topic.get("Topic ID")), "name": name, "record_type": record_type, "record_id": business_id})
            if len(created) >= max(1, min(limit, 20)):
                break
        lines = ["# 主题建议", ""]
        if created:
            lines.extend(f"- {item['name']}（{item['topic_id']}）" for item in created)
        else:
            lines.append("当前没有明显的未归类内容，暂不创建新主题。")
        content = "\n".join(lines)
        document = self._cli.create_document(title=f"主题建议 - {now_beijing():%Y-%m-%d}", content=content)
        url = _text(document.get("url"))
        self._create_review_record(title="主题建议", review_type="专题复盘", summary=content, document_url=url)
        return {"ok": True, "document": url, "created_topics": created}

    def topic_relations(self, *, limit: int = 20) -> dict[str, Any]:
        topics = self._all(self._config.tables.topics)
        links = self._all(self._config.tables.knowledge_links)
        members: dict[str, set[tuple[str, str]]] = {_text(row.get("Topic ID")): set() for row in topics if _text(row.get("Topic ID"))}
        for link in links:
            from_type, from_id = _text(link.get("From Type")), _text(link.get("From ID"))
            to_type, to_id = _text(link.get("To Type")), _text(link.get("To ID"))
            if from_type == "topic" and to_type != "topic" and from_id in members:
                members[from_id].add((to_type, to_id))
            if to_type == "topic" and from_type != "topic" and to_id in members:
                members[to_id].add((from_type, from_id))
        topic_names = {_text(row.get("Topic ID")): _text(row.get("主题名称")) for row in topics}
        existing_pairs = {
            frozenset((_text(row.get("From ID")), _text(row.get("To ID"))))
            for row in links
            if _text(row.get("From Type")) == "topic" and _text(row.get("To Type")) == "topic"
        }
        ids = sorted(members)
        suggestions: list[dict[str, Any]] = []
        for index, left in enumerate(ids):
            for right in ids[index + 1:]:
                shared = members[left] & members[right]
                if not shared:
                    continue
                ratio = len(shared) / max(1, min(len(members[left]), len(members[right])))
                if ratio < 0.25:
                    continue
                pair = frozenset((left, right))
                if pair not in existing_pairs:
                    self._knowledge.link_records("topic", left, "topic", right, relation="related_to", confidence=round(ratio, 2))
                    existing_pairs.add(pair)
                suggestions.append({
                    "from_topic_id": left,
                    "from_topic": topic_names.get(left, left),
                    "to_topic_id": right,
                    "to_topic": topic_names.get(right, right),
                    "confidence": round(ratio, 2),
                    "shared_records": [f"{kind}:{record_id}" for kind, record_id in sorted(shared)],
                })
        suggestions.sort(key=lambda item: (-item["confidence"], item["from_topic"], item["to_topic"]))
        suggestions = suggestions[:max(1, min(limit, 100))]
        lines = ["# 主题关联建议", ""]
        if suggestions:
            for item in suggestions:
                lines.extend([f"## {item['from_topic']} ↔ {item['to_topic']}", "", f"- 关联强度：{item['confidence']}", "- 共同资料：" + "、".join(item["shared_records"]), ""])
        else:
            lines.append("当前主题之间没有达到阈值的共同资料，暂不建立新关联。")
        content = "\n".join(lines)
        document = self._cli.create_document(title=f"主题关联建议 - {now_beijing():%Y-%m-%d}", content=content)
        url = _text(document.get("url"))
        self._create_review_record(title="主题关联建议", review_type="专题复盘", summary=content, document_url=url)
        return {"ok": True, "document": url, "relations": suggestions}

    def viewpoint_evolution(self, *, limit: int = 20) -> dict[str, Any]:
        thoughts = [row for row in self._all(self._config.tables.thoughts) if _text(row.get("类型")) in {"灵感", "观点", "观察", "疑问", ""}]
        thoughts.sort(key=lambda row: _text(row.get("Updated At") or row.get("Created At")))
        timeline = "\n".join(
            f"- {_text(row.get('Updated At') or row.get('Created At'))} | {_text(row.get('标题'))} | {_text(row.get('AI整理') or row.get('内容'))[:1200]}"
            for row in thoughts[-max(1, min(limit, 100)):]
        )
        prompt = f"""基于以下时间线整理个人观点演变，只输出 Markdown。\n{timeline or '暂无观点记录。'}\n要求：按时间归纳早期观点、转折点、当前观点、持续疑问和下一步验证；明确区分原文事实与归纳，不编造未出现的观点。"""
        generated = self._adapter.generate_text(prompt, instructions="你是个人知识复盘助手，不替用户发明观点。", max_output_tokens=8192).text.strip()
        content = generated or "# 个人观点演变\n\n" + (timeline or "暂无观点记录。")
        document = self._cli.create_document(title=f"个人观点演变 - {now_beijing():%Y-%m-%d}", content=content)
        url = _text(document.get("url"))
        self._create_review_record(title="个人观点演变", review_type="专题复盘", summary=content, document_url=url)
        return {"ok": True, "document": url, "summary": content[:1200], "thought_count": len(thoughts)}

    def learning_path(self, *, limit: int = 10) -> dict[str, Any]:
        topics = self._all(self._config.tables.topics)
        questions = self._all(self._config.tables.questions)
        notes = self._all(self._config.tables.notes)
        context = "\n".join([
            "主题：" + "；".join(f"{_text(row.get('主题名称'))}（{_text(row.get('状态'))}）" for row in topics[:limit]),
            "开放问题：" + "；".join(_text(row.get("问题")) for row in questions if _text(row.get("状态")) in {"待研究", "研究中"})[:4000],
            "笔记：" + "；".join(_text(row.get("标题")) for row in notes[:limit]),
        ])
        prompt = f"""基于个人知识库生成学习路径，只输出 Markdown。\n{context}\n要求：给出 3-7 个阶段的顺序、每阶段目标、先修知识、推荐主题/问题、产出物和验收方式；优先解决缺证据和开放问题，不编造资料。"""
        generated = self._adapter.generate_text(prompt, instructions="你是学习路径规划助手，基于现有知识结构给建议。", max_output_tokens=8192).text.strip()
        fallback = ["# 学习路径建议", "", "## 第一阶段：补齐证据", "- 优先处理 Evidence 不足的主题。", "", "## 第二阶段：研究开放问题", "- 逐个回答问题并沉淀 Evidence。", "", "## 第三阶段：创作输出", "- 将研究结论转成文章或分享稿。"]
        content = generated or "\n".join(fallback)
        document = self._cli.create_document(title=f"学习路径建议 - {now_beijing():%Y-%m-%d}", content=content)
        url = _text(document.get("url"))
        self._create_review_record(title="学习路径建议", review_type="专题复盘", summary=content, document_url=url)
        return {"ok": True, "document": url, "summary": content[:1200]}
    def due_reviews(self, *, limit: int = 50) -> list[dict[str, Any]]:
        now = now_beijing()
        rows = []
        for note in self._all(self._config.tables.notes):
            due = _datetime(note.get("Review Due At"))
            if due is not None and due <= now:
                rows.append({
                    "note_id": _text(note.get("Note ID")),
                    "title": _text(note.get("标题")),
                    "due_at": format_feishu_datetime(due),
                    "review_count": self._integer(note.get("Review Count")),
                })
        rows.sort(key=lambda item: (item["due_at"], item["note_id"]))
        return rows[:max(1, min(limit, 200))]

    def mark_reviewed(self, note_id: str) -> dict[str, Any]:
        note = next((row for row in self._all(self._config.tables.notes) if _text(row.get("Note ID")) == note_id), None)
        if not note:
            raise ValueError(f"Note not found: {note_id}")
        count = self._integer(note.get("Review Count")) + 1
        intervals = (1, 3, 7, 14, 30, 60, 120, 240)
        days = intervals[min(count - 1, len(intervals) - 1)]
        now = now_beijing()
        due = now + timedelta(days=days)
        self._cli.batch_update(base_token=self._config.base_token, table_id=self._config.tables.notes, updates={_text(note.get("record_id")): {"Review Count": count, "Last Reviewed At": format_feishu_datetime(now), "Review Due At": format_feishu_datetime(due), "Updated At": format_feishu_datetime(now)}}, as_identity=self._config.bot.base_identity)
        return {"ok": True, "note_id": note_id, "review_count": count, "last_reviewed_at": format_feishu_datetime(now), "next_review_at": format_feishu_datetime(due), "interval_days": days}

    def _create_review_record(self, *, title: str, review_type: str, summary: str, document_url: str) -> str:
        review_id = f"review-{uuid.uuid4().hex[:12]}"
        now = now_beijing()
        self._cli.create_records(base_token=self._config.base_token, table_id=self._config.tables.reviews, records=[{"Review ID": review_id, "标题": title, "类型": review_type, "范围开始": format_feishu_datetime(now), "范围结束": format_feishu_datetime(now), "状态": "已完成", "摘要": summary[:8000], "报告文档": document_url, "Updated At": format_feishu_datetime(now)}], as_identity=self._config.bot.base_identity)
        return review_id

    def _in_period(self, row: dict[str, Any], start: datetime, end: datetime) -> bool:
        value = _datetime(row.get("Updated At") or row.get("创建时间") or row.get("Created At"))
        return value is None or start <= value <= end

    @staticmethod
    def _integer(value: Any) -> int:
        try:
            return int(float(_text(value)))
        except (TypeError, ValueError):
            return 0

    def _all(self, table: str) -> list[dict[str, Any]]:
        return self._cli.list_records(base_token=self._config.base_token, table_id=table, fields=[], limit=2000, as_identity=self._config.bot.base_identity)

    @staticmethod
    def _fallback_report(label: str, start: datetime, end: datetime, notes: list[dict[str, Any]], thoughts: list[dict[str, Any]], questions: list[dict[str, Any]]) -> str:
        lines = [f"# 个人知识{label}", "", f"- 周期：{format_feishu_datetime(start)} 至 {format_feishu_datetime(end)}", f"- 新增/更新笔记：{len(notes)}", f"- 新增灵感：{len(thoughts)}", f"- 待研究问题：{len(questions)}", "", "## 本周期内容"]
        lines.extend(f"- 笔记：{_text(row.get('标题'))}" for row in notes)
        lines.extend(f"- 灵感：{_text(row.get('标题'))}" for row in thoughts)
        if not notes and not thoughts:
            lines.append("- 暂无新增内容。")
        lines.extend(["", "## 待研究问题"])
        lines.extend(f"- {_text(row.get('问题'))}" for row in questions)
        if not questions:
            lines.append("- 暂无。")
        return "\n".join(lines)

    @staticmethod
    def _fallback_gaps(open_questions: list[dict[str, Any]], thin_topics: list[dict[str, Any]], unlinked_notes: list[dict[str, Any]], created: list[dict[str, str]]) -> str:
        lines = ["# 知识缺口分析", "", f"- 开放问题：{len(open_questions)}", f"- 证据不足主题：{len(thin_topics)}", f"- 未归类笔记：{len(unlinked_notes)}", "", "## 新研究问题"]
        lines.extend(f"- {item['question']}" for item in created)
        if not created:
            lines.append("- 当前没有足够数据生成新的研究问题。")
        return "\n".join(lines)


class ReviewExecutor(JobExecutor):
    def __init__(self, config: AgentAppConfig, adapter: ModelAdapter, *, cli: LarkCli | None = None) -> None:
        self._service = ReviewService(config, adapter, cli=cli)

    def execute(self, context: ExecutionContext) -> ExecutionResult:
        payload = self._payload(context.job.input_content)
        command = str(payload.get("command") or context.job.input_content).strip()
        try:
            limit = max(1, min(int(payload.get("limit") or 20), 50))
        except (TypeError, ValueError):
            limit = 20
        context.update_stage("review_context", 20)
        if command in {"monthly_report", "monthly", "月报", "生成月报"}:
            result = self._service.generate_report("monthly", limit=limit)
        elif command in {"knowledge_gaps", "知识缺口", "分析知识缺口"}:
            result = self._service.knowledge_gaps(limit=limit, priority=context.job.priority or "P1")
        elif command in {"suggest_topics", "主题建议", "建议主题"}:
            result = self._service.suggest_topics(limit=limit)
        elif command in {"topic_relations", "主题关系", "主题关联建议"}:
            result = self._service.topic_relations(limit=limit)
        elif command in {"viewpoint_evolution", "观点演变", "观点变化"}:
            result = self._service.viewpoint_evolution(limit=limit)
        elif command in {"learning_path", "学习路径"}:
            result = self._service.learning_path(limit=limit)
        else:
            result = self._service.generate_report("weekly", limit=limit)
        document = str(result.get("document") or "")
        context.checkpoint("review_writeback", 95, artifact_type="document", artifact=document, metadata={"completed_stages": ["review_context", "review_writeback"], "command": command})
        return ExecutionResult(result_document=document, metadata={"completed_stages": ["review_context", "review_writeback"], "review": result})

    @staticmethod
    def _payload(value: str) -> dict[str, Any]:
        try:
            payload = json.loads(value)
        except (json.JSONDecodeError, TypeError):
            return {"command": value.strip()}
        return payload if isinstance(payload, dict) else {"command": value.strip()}









