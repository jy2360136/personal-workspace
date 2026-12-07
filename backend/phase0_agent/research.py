from __future__ import annotations

import json
import uuid
from typing import Any

from .adapter import ModelAdapter
from .agent_jobs import format_feishu_datetime, now_beijing
from .agent_runner import ExecutionContext, ExecutionResult, JobExecutor
from .config import AgentAppConfig
from .feishu_cli import LarkCli
from .knowledge import KnowledgeService
from .knowledge_index import KnowledgeIndex
from .web_research import ExternalDocument, ResearchCollector


def _text(value: Any) -> str:
    if isinstance(value, list):
        return " ".join(_text(item) for item in value)
    if isinstance(value, dict):
        return str(value.get("text") or value.get("name") or value.get("value") or "").strip()
    return str(value or "").strip()


class ResearchExecutor(JobExecutor):
    def __init__(self, config: AgentAppConfig, adapter: ModelAdapter, *, cli: LarkCli | None = None, collector: ResearchCollector | None = None) -> None:
        self._config = config
        self._adapter = adapter
        self._cli = cli or LarkCli()
        self._knowledge = KnowledgeService(config, cli=self._cli)
        self._collector = collector or ResearchCollector.from_env()

    def execute(self, context: ExecutionContext) -> ExecutionResult:
        payload = self._parse(context.job.input_content)
        query = str(payload.get("query") or context.job.title).strip()
        topic_id = str(payload.get("topic_id") or "").strip()
        question_id = str(payload.get("question_id") or "").strip()
        urls = [str(url).strip() for url in payload.get("urls", []) if str(url).strip()]
        topic = self._find(self._config.tables.topics, "Topic ID", topic_id) if topic_id else None
        question = self._find(self._config.tables.questions, "Question ID", question_id) if question_id else None
        if question and not query:
            query = _text(question.get("问题"))
        if not topic:
            topic = self._knowledge.create_topic(name=query[:80] or "未命名研究", topic_type="研究主题", description=query, status="研究中")
            topic_id = _text(topic.get("Topic ID"))
        if question:
            self._knowledge.attach_to_topic(record_type="question", record_id=question_id, topic_id=topic_id, relation="researches")
        context.update_stage("research_scope", 10)
        bundle = self._knowledge.get_topic_bundle(topic_id)
        local = self._bundle_text(bundle)
        if not local:
            docs = KnowledgeIndex(self._config, cli=self._cli).search(query, limit=8)
            local = "\n".join(f"[{item['doc_type']}:{item['doc_id']}] {item['title']}\n{item['content'][:1200]}" for item in docs)
        plan_prompt = f"""为研究问题制定计划，只输出 Markdown。\n问题：{query}\n已有知识：{local or '暂无'}\n包括子问题、需要验证的前提、资料来源、步骤、反方观点、报告结构。"""
        plan = self._adapter.generate_text(plan_prompt, instructions="你是严谨的研究规划助手，不编造事实。", max_output_tokens=8192).text.strip()
        context.checkpoint("research_plan", 30, metadata={"completed_stages": ["research_scope", "research_plan"], "topic_id": topic_id, "question_id": question_id})
        external = self._collector.collect(query, urls=urls, limit=max(1, min(10, int(payload.get("limit") or 5))))
        evidence_ids = self._save_evidence(external, topic_id, question_id)
        context.update_stage("research_report", 60)
        external_text = "\n\n".join(f"[E{i}] {doc.title}\n{doc.url}\n{doc.text[:6000]}" for i, doc in enumerate(external, 1))
        report_prompt = f"""基于材料撰写研究报告，只输出 Markdown。\n问题：{query}\n计划：{plan}\n本地知识：{local or '暂无'}\n外部资料：{external_text or '暂无'}\n要求：区分事实、来源观点和归纳；只引用 E1/E2；无外部资料时明确证据不足；包含摘要、关键发现、证据、分歧、结论、待验证问题、参考来源。"""
        report = self._adapter.generate_text(report_prompt, instructions="你是严谨的研究报告助手，不编造来源。", max_output_tokens=8192).text.strip()
        document = self._cli.create_document(title=f"研究报告 - {query[:80]}", content=report)
        document_url = str(document.get("url") or "")
        now = format_feishu_datetime(now_beijing())
        topic_record = self._find(self._config.tables.topics, "Topic ID", topic_id)
        if topic_record:
            self._cli.batch_update(base_token=self._config.base_token, table_id=self._config.tables.topics, updates={str(topic_record["record_id"]): {"状态": "待创作", "Evidence IDs": ", ".join(evidence_ids), "Updated At": now}}, as_identity=self._config.bot.base_identity)
        if question:
            self._cli.batch_update(base_token=self._config.base_token, table_id=self._config.tables.questions, updates={str(question["record_id"]): {"状态": "已解决", "研究结论": report[:8000], "Evidence IDs": ", ".join(evidence_ids), "Updated At": now}}, as_identity=self._config.bot.base_identity)
        context.checkpoint("research_writeback", 95, artifact_type="document", artifact=document_url, metadata={"completed_stages": ["research_scope", "research_plan", "research_report", "research_writeback"], "topic_id": topic_id, "question_id": question_id, "evidence_ids": evidence_ids})
        return ExecutionResult(result_document=document_url, metadata={"completed_stages": ["research_scope", "research_plan", "research_report", "research_writeback"], "research_document": document_url, "topic_id": topic_id, "question_id": question_id, "evidence_ids": evidence_ids})

    def _parse(self, value: str) -> dict[str, Any]:
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return {"query": value.strip()}
        return parsed if isinstance(parsed, dict) else {"query": value.strip()}

    def _find(self, table: str, id_field: str, value: str) -> dict[str, Any] | None:
        return next((item for item in self._cli.list_records(base_token=self._config.base_token, table_id=table, fields=[], limit=2000, as_identity=self._config.bot.base_identity) if _text(item.get(id_field)) == value), None)

    def _bundle_text(self, bundle: dict[str, list[dict[str, Any]]]) -> str:
        fields = {"thoughts": ["标题", "内容", "AI整理"], "notes": ["标题", "内容", "标签"], "questions": ["问题", "原因", "研究结论"], "sources": ["标题", "摘要", "原始链接"]}
        lines = []
        for key, names in fields.items():
            for item in bundle.get(key, []):
                lines.append(" | ".join(f"{name}: {_text(item.get(name))}" for name in names if _text(item.get(name))))
        return "\n".join(lines)[:25000]

    def _save_evidence(self, docs: list[ExternalDocument], topic_id: str, question_id: str) -> list[str]:
        ids: list[str] = []
        existing = self._cli.list_records(base_token=self._config.base_token, table_id=self._config.tables.evidence, fields=[], limit=2000, as_identity=self._config.bot.base_identity)
        by_url = {(_text(item.get("Topic ID")), _text(item.get("原始来源"))): _text(item.get("Evidence ID")) for item in existing}
        for doc in docs:
            key = (topic_id, doc.url)
            evidence_id = by_url.get(key)
            if not evidence_id:
                evidence_id = f"evidence-{uuid.uuid4().hex[:12]}"
                self._cli.create_records(base_token=self._config.base_token, table_id=self._config.tables.evidence, records=[{"Evidence ID": evidence_id, "标题": doc.title[:200], "内容摘要": (doc.snippet or doc.text)[:8000], "原始来源": doc.url, "来源类型": "网页", "Topic ID": topic_id, "Question ID": question_id, "可信度": "待评估", "备注": "外部研究自动收集"}], as_identity=self._config.bot.base_identity)
                by_url[key] = evidence_id
            ids.append(evidence_id)
            self._knowledge.link_records("evidence", evidence_id, "topic", topic_id, relation="supports", confidence=0.5)
            if question_id:
                self._knowledge.link_records("evidence", evidence_id, "question", question_id, relation="supports", confidence=0.5)
        return ids

