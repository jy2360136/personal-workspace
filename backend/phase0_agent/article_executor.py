from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

from .adapter import ModelAdapter
from .agent_jobs import format_feishu_datetime, now_beijing
from .agent_runner import ExecutionContext, ExecutionResult, JobExecutor
from .article import ArticleDocument, ArticleExtractor
from .config import AgentAppConfig
from .feishu_cli import LarkCli
from .keyword import extract_keywords, keyword_text
from .knowledge_cards import KnowledgeCardService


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


class ArticleExecutor(JobExecutor):
    def __init__(self, config: AgentAppConfig, adapter: ModelAdapter, *, cli: LarkCli | None = None, extractor: ArticleExtractor | None = None) -> None:
        self._config = config
        self._adapter = adapter
        self._cli = cli or LarkCli()
        self._extractor = extractor or ArticleExtractor()
        self._cards = KnowledgeCardService(config, cli=self._cli)

    def execute(self, context: ExecutionContext) -> ExecutionResult:
        payload = self._parse(context.job.input_content)
        url = str(payload.get("url") or context.job.input_content).strip()
        inbox_id = str(payload.get("inbox_id") or "").strip()
        context.update_stage("article_fetch", 15)
        article = self._extractor.extract(url)
        context.checkpoint("article_fetch", 35, metadata={"completed_stages": ["article_fetch"], "article_url": article.url, "article_title": article.title})
        context.update_stage("article_analyze", 55)
        analysis = self._analyze(article)
        keywords = self._canonical_keywords(article, analysis)
        context.checkpoint("article_analyze", 70, metadata={"completed_stages": ["article_fetch", "article_analyze"], "keywords": keywords})
        context.update_stage("article_writeback", 80)
        document_url = self._create_study_document(article, analysis, keywords)
        source_id, card_ids = self._write_source_and_children(article, analysis, keywords, document_url, context.job.job_id, inbox_id)
        self._update_inbox(inbox_id=inbox_id, url=article.url, title=article.title, platform=article.site, summary=str(analysis.get("summary") or article.excerpt), keywords=keywords, job_id=context.job.job_id)
        context.checkpoint("article_writeback", 95, artifact_type="document", artifact=document_url, metadata={"completed_stages": ["article_fetch", "article_analyze", "article_writeback"], "source_id": source_id, "study_document": document_url, "keywords": keywords})
        return ExecutionResult(result_document=document_url, metadata={"article_url": article.url, "study_document": document_url, "source_id": source_id, "keywords": keywords, "card_ids": card_ids, "cards_created": len(card_ids)})

    def _analyze(self, article: ArticleDocument) -> dict[str, Any]:
        prompt = f"""请分析下面的文章，并只输出 JSON 对象。\n标题：{article.title}\n作者：{article.author or '未知'}\n正文：\n{article.text[:60000]}\n\n结构：\n{{\n  \"summary\": \"200-500字中文摘要\",\n  \"keywords\": [\"3-10个稳定关键词\"],\n  \"insights\": [{{\"title\": \"观点标题\", \"content\": \"观点说明\"}}],\n  \"questions\": [{{\"question\": \"值得继续研究的问题\", \"reason\": \"原因\", \"priority\": \"P1\"}}]\n}}\n规则：只依据文章内容；区分作者观点、事实和你的归纳；关键词尽量使用可复用的上位概念，不要输出泛词。"""
        try:
            result = self._adapter.generate_text(prompt, instructions="你是严谨的中文阅读分析助手，不编造事实。", max_output_tokens=8192).text.strip()
            parsed = self._extract_json(result)
        except Exception:
            parsed = {}
        summary = str(parsed.get("summary") or article.excerpt or article.text[:800]).strip()
        insights = [item for item in parsed.get("insights", []) if isinstance(item, dict)] if isinstance(parsed.get("insights"), list) else []
        questions = [item for item in parsed.get("questions", []) if isinstance(item, dict)] if isinstance(parsed.get("questions"), list) else []
        keywords = parsed.get("keywords") if isinstance(parsed.get("keywords"), list) else []
        return {"summary": summary, "insights": insights[:30], "questions": questions[:30], "keywords": [str(item) for item in keywords]}

    def _canonical_keywords(self, article: ArticleDocument, analysis: dict[str, Any]) -> list[str]:
        raw = [str(item) for item in analysis.get("keywords", [])]
        if not raw:
            raw = extract_keywords(f"{article.title}\n{analysis.get('summary', '')}\n{article.text[:12000]}", limit=10)
        return [item for item in keyword_text(raw).split(", ") if item]

    def _create_study_document(self, article: ArticleDocument, analysis: dict[str, Any], keywords: list[str]) -> str:
        lines = [f"# {article.title}", "", f"- 来源：{article.site}", f"- 作者：{article.author or '未知'}", f"- 发布日期：{article.published_at or '未知'}", f"- 原文链接：{article.url}", "", "## 摘要", "", str(analysis.get("summary") or "暂无"), "", "## 关键词", "", ", ".join(keywords) or "暂无", "", "## 核心观点"]
        insights = analysis.get("insights", [])
        if insights:
            for item in insights:
                lines.extend([f"### {_text(item.get('title')) or '观点'}", "", _text(item.get("content")) or "暂无", ""])
        else:
            lines.extend(["暂无", ""])
        lines.extend(["## 待研究问题"])
        questions = analysis.get("questions", [])
        if questions:
            for item in questions:
                lines.append(f"- {_text(item.get('question'))}（{_text(item.get('priority')) or 'P2'}）")
        else:
            lines.append("- 暂无")
        lines.extend(["", "---", "", "## 原文正文", "", article.text])
        document = self._cli.create_document(title=f"学习档案 - {article.title}", content="\n".join(lines))
        return str(document.get("url") or "")

    def _write_source_and_children(self, article: ArticleDocument, analysis: dict[str, Any], keywords: list[str], document_url: str, job_id: str, inbox_id: str) -> tuple[str, list[str]]:
        source_id = f"wechat-{hashlib.sha1(article.url.encode('utf-8')).hexdigest()[:12]}"
        source_payload = {
            "Source ID": source_id,
            "标题": article.title,
            "来源类型": ["文章"],
            "原始链接": article.url,
            "平台": article.site,
            "作者": article.author,
            "内容状态": ["已完成"],
            "学习档案": document_url,
            "摘要": analysis.get("summary") or "",
            "Job ID": job_id,
            "Inbox ID": inbox_id,
        }
        source_record_ids = self._cli.create_records(base_token=self._config.base_token, table_id=self._config.tables.sources, records=[source_payload])
        card_ids = self._cards.create_article_cards(
            source_id=source_id,
            source_title=article.title,
            source_url=article.url,
            inbox_id=inbox_id,
            job_id=job_id,
            analysis=analysis,
            tags=keywords,
        )
        if source_record_ids:
            self._cli.batch_update(
                base_token=self._config.base_token,
                table_id=self._config.tables.sources,
                updates={source_record_ids[0]: {"Card IDs": ", ".join(card_ids)}},
            )
        return source_id, card_ids

    def _update_inbox(self, *, inbox_id: str, url: str, title: str, platform: str, summary: str, keywords: list[str], job_id: str) -> None:
        if not inbox_id:
            return
        result_text = f"摘要：{summary}\n\n关键词：{', '.join(keywords)}\n\n原文：{url}"
        self._cli.batch_update(base_token=self._config.base_token, table_id=self._config.tables.inbox, updates={inbox_id: {"标题": title[:200], "原始输入": title, "输入类型": "文章链接", "来源平台": platform, "状态": "已归档", "处理任务": job_id, "处理结果": result_text, "备注": url}}, as_identity=self._config.bot.base_identity)

    def _parse(self, value: str) -> dict[str, Any]:
        try:
            payload = json.loads(value)
        except (json.JSONDecodeError, TypeError):
            return {"url": value.strip()}
        return payload if isinstance(payload, dict) else {"url": value.strip()}

    @staticmethod
    def _extract_json(value: str) -> dict[str, Any]:
        start = value.find("{")
        end = value.rfind("}")
        if start < 0 or end <= start:
            return {}
        try:
            parsed = json.loads(value[start:end + 1])
        except json.JSONDecodeError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
