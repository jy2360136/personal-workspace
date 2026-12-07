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


class CreationExecutor(JobExecutor):
    def __init__(self, config: AgentAppConfig, adapter: ModelAdapter, *, cli: LarkCli | None = None) -> None:
        self._config = config
        self._adapter = adapter
        self._cli = cli or LarkCli()
        self._knowledge = KnowledgeService(config, cli=self._cli)

    def execute(self, context: ExecutionContext) -> ExecutionResult:
        payload = self._parse(context.job.input_content)
        title = str(payload.get("title") or context.job.title or "未命名创作").strip()
        instruction = str(payload.get("instruction") or payload.get("brief") or "").strip()
        content_type = str(payload.get("content_type") or "文章").strip()
        topic_id = str(payload.get("topic_id") or "").strip()
        question_id = str(payload.get("question_id") or "").strip()
        evidence_ids = [str(item).strip() for item in payload.get("evidence_ids", []) if str(item).strip()]
        topic = self._find(self._config.tables.topics, "Topic ID", topic_id) if topic_id else None
        if not topic:
            topic = self._knowledge.create_topic(name=title[:120], topic_type="创作选题", description=instruction or title, status="待创作")
            topic_id = _text(topic.get("Topic ID"))
        if question_id:
            self._knowledge.attach_to_topic(record_type="question", record_id=question_id, topic_id=topic_id, relation="answers")
        context.update_stage("draft_context", 10)
        context_text = self._collect_context(topic_id, question_id=question_id, evidence_ids=evidence_ids, instruction=instruction)
        outline_prompt = f"""为以下创作任务生成可直接使用的中文大纲，只输出 Markdown。\n标题：{title}\n内容类型：{content_type}\n创作要求：{instruction or '基于已有知识，形成有观点、有证据、结构清晰的内容。'}\n可用资料：\n{context_text or '暂无，明确标注为个人观点与待验证内容。'}\n要求：包含目标读者、核心论点、章节层级、每节要点、需要的证据、开头和结尾策略。"""
        outline = self._adapter.generate_text(outline_prompt, instructions="你是严谨的内容策划助手，不编造事实或来源。", max_output_tokens=8192).text.strip()
        context.checkpoint("draft_outline", 35, metadata={"completed_stages": ["draft_context", "draft_outline"], "topic_id": topic_id, "question_id": question_id})
        draft_prompt = f"""基于大纲和资料写出完整初稿，只输出 Markdown。\n标题：{title}\n内容类型：{content_type}\n创作要求：{instruction or '清楚、具体、有个人判断，避免空话。'}\n大纲：\n{outline}\n资料：\n{context_text or '暂无外部资料；涉及事实时必须标注待验证，不得虚构引用。'}\n要求：正文完整可读；区分事实、引用和个人观点；不要编造链接、数字或研究结论；文末列出待补充证据和可继续打磨的问题。"""
        draft = self._adapter.generate_text(draft_prompt, instructions="你是中文写作助手。事实必须可追溯，不确定内容明确标注。", max_output_tokens=16384).text.strip()
        context.update_stage("draft_writeback", 78)
        document = self._cli.create_document(title=f"{title[:80]} - 初稿", content=draft)
        document_url = _text(document.get("url"))
        draft_id = f"draft-{uuid.uuid4().hex[:12]}"
        now = format_feishu_datetime(now_beijing())
        self._cli.create_records(base_token=self._config.base_token, table_id=self._config.tables.drafts, records=[{"Draft ID": draft_id, "标题": title, "内容类型": content_type if content_type in {"文章", "视频口播稿", "短视频脚本", "研究报告", "学习分享"} else "其他", "大纲": outline[:50_000], "内容文档": document_url, "状态": "初稿", "Topic ID": topic_id, "Evidence IDs": ", ".join(evidence_ids), "Updated At": now}], as_identity=self._config.bot.base_identity)
        if topic_id:
            self._knowledge.attach_to_topic(record_type="draft", record_id=draft_id, topic_id=topic_id, relation="creates")
            self._set_topic_status(topic_id, "创作中")
        context.checkpoint("draft_writeback", 95, artifact_type="document", artifact=document_url, metadata={"completed_stages": ["draft_context", "draft_outline", "draft_writeback"], "topic_id": topic_id, "draft_id": draft_id, "evidence_ids": evidence_ids})
        return ExecutionResult(result_document=document_url, metadata={"completed_stages": ["draft_context", "draft_outline", "draft_writeback"], "draft_document": document_url, "draft_id": draft_id, "topic_id": topic_id, "evidence_ids": evidence_ids})

    def _collect_context(self, topic_id: str, *, question_id: str, evidence_ids: list[str], instruction: str) -> str:
        lines: list[str] = []
        if topic_id:
            bundle = self._knowledge.get_topic_bundle(topic_id)
            for key, fields in {
                "thoughts": ("标题", "内容", "AI整理"),
                "notes": ("标题", "内容", "标签"),
                "sources": ("标题", "摘要", "原始链接"),
                "questions": ("问题", "原因", "研究结论"),
                "evidence": ("标题", "内容摘要", "原始来源"),
            }.items():
                for item in bundle.get(key, []):
                    values = [f"{field}: {_text(item.get(field))}" for field in fields if _text(item.get(field))]
                    if values:
                        lines.append(f"[{key}] " + " | ".join(values))
        question = self._find(self._config.tables.questions, "Question ID", question_id) if question_id else None
        if question:
            lines.append("[question] " + " | ".join(f"{field}: {_text(question.get(field))}" for field in ("问题", "原因", "研究结论") if _text(question.get(field))))
        for evidence_id in evidence_ids:
            evidence = self._find(self._config.tables.evidence, "Evidence ID", evidence_id)
            if evidence:
                lines.append("[evidence] " + " | ".join(f"{field}: {_text(evidence.get(field))}" for field in ("标题", "内容摘要", "原始来源") if _text(evidence.get(field))))
        context = "\n".join(lines)[:45_000]
        if not context and instruction:
            hits = KnowledgeIndex(self._config, cli=self._cli).search(instruction, limit=8)
            context = "\n".join(f"[{item['doc_type']}:{item['doc_id']}] {item['title']}\n{item['content'][:1500]}" for item in hits)[:45_000]
        return context

    def _set_topic_status(self, topic_id: str, status: str) -> None:
        topic = self._find(self._config.tables.topics, "Topic ID", topic_id)
        if topic:
            self._cli.batch_update(base_token=self._config.base_token, table_id=self._config.tables.topics, updates={str(topic["record_id"]): {"状态": status, "Updated At": format_feishu_datetime(now_beijing())}}, as_identity=self._config.bot.base_identity)

    def _parse(self, value: str) -> dict[str, Any]:
        try:
            parsed = json.loads(value)
        except (json.JSONDecodeError, TypeError):
            return {"instruction": value.strip()}
        return parsed if isinstance(parsed, dict) else {"instruction": value.strip()}

    def _find(self, table: str, id_field: str, value: str) -> dict[str, Any] | None:
        if not value:
            return None
        rows = self._cli.list_records(base_token=self._config.base_token, table_id=table, fields=[], limit=2000, as_identity=self._config.bot.base_identity)
        return next((item for item in rows if _text(item.get(id_field)) == value), None)






