from __future__ import annotations

import argparse
import json
import re
import sys
import threading
import traceback
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from personal_ai_os.config import get_settings  # noqa: E402
from phase0_agent.adapter import ModelAdapter, build_model_adapter  # noqa: E402
from phase0_agent.article import ArticleDocument, ArticleExtractor  # noqa: E402
from phase0_agent.cli import load_dotenv  # noqa: E402
from phase0_agent.config import AgentAppConfig  # noqa: E402
from phase0_agent.device import DeviceIdentity  # noqa: E402
from phase0_agent.video.analysis import TranscriptAnalyzer  # noqa: E402
from phase0_agent.video.asr import create_asr_adapter  # noqa: E402
from phase0_agent.video.media import YtDlpMediaService  # noqa: E402
from phase0_agent.video.models import Transcript, TranscriptSegment, VideoAnalysis, VideoMetadata  # noqa: E402
from phase0_agent.video.subtitles import PlatformSubtitleService  # noqa: E402


def utc_now() -> str:
    return datetime.now().astimezone().isoformat()


def parse_json_text(value: str) -> dict[str, Any]:
    text = str(value or "").strip()
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("model output did not contain a JSON object")
    payload = json.loads(text[start : end + 1])
    if not isinstance(payload, dict):
        raise ValueError("model output JSON is not an object")
    return payload


def summary_from_video(analysis: VideoAnalysis) -> str:
    return (analysis.one_sentence_summary or analysis.overview or "暂无摘要").strip()


def normalize_note_key(title: str) -> str:
    return re.sub(r"[\s\W_]+", "", title or "", flags=re.UNICODE).lower()


def is_learning_noise_note(title: str) -> bool:
    normalized = str(title or "").strip()
    noise_markers = (
        "商业推广", "广告", "带货", "优惠券", "小程序", "赞助", "促销",
        "下单", "购买链接", "购买渠道", "价格对比", "备注积分",
        "点赞", "在看", "转发", "三连", "星标", "订阅", "关注公众号",
    )
    return any(marker in normalized for marker in noise_markers)


def split_source_sentences(text: str) -> list[str]:
    return [item.strip() for item in re.findall(r"[^。！？!?；;\n]+[。！？!?；;]?", text or "") if item.strip()]


def fallback_sections(text: str, preferred_title: str = "") -> list[dict[str, Any]]:
    sentences = split_source_sentences(text)
    if not sentences:
        return []
    transition = re.compile(r"^(第[一二三四五六七八九十百\d]+[，,、是:：]|首先[，,]?|其次[，,]?|最后[，,]?|接下来[，,]?|此外[，,]?|另一个[，,]?)")
    starts = [0]
    for index, sentence in enumerate(sentences[1:], 1):
        if transition.match(sentence):
            starts.append(index)

    groups: list[list[str]] = []
    if len(starts) >= 3:
        if starts[0] > 0:
            groups.append(sentences[:starts[0]])
        for position, start in enumerate(starts):
            end = starts[position + 1] if position + 1 < len(starts) else len(sentences)
            groups.append(sentences[start:end])
    else:
        target = 1500
        current: list[str] = []
        size = 0
        for sentence in sentences:
            if current and size + len(sentence) > target:
                groups.append(current)
                current = []
                size = 0
            current.append(sentence)
            size += len(sentence)
        if current:
            groups.append(current)

    sections: list[dict[str, Any]] = []
    for group in groups:
        group = [item for item in group if item]
        if not group:
            continue
        first = group[0].strip()
        title_source = transition.sub("", first).strip()
        title = re.split(r"[。！？!?；;]", title_source)[0].strip()[:30] or f"第 {len(sections) + 1} 节"
        if len(title) < 6:
            title = "；".join(group[:2])[:30].strip() or f"第 {len(sections) + 1} 节"
        if not sections and preferred_title:
            title = preferred_title[:48]
        joined_group = "".join(group)
        if len(joined_group) < 220 and any(marker in joined_group for marker in ("点赞", "在看", "转发", "星标", "订阅", "关注公众号")):
            title = "结尾与互动"
        summary = "；".join(group[:3]).strip()[:600]
        sections.append({"title": title, "summary": summary, "end_quote": group[-1].strip()})
    return sections


def section_shape_is_valid(text: str, sections: list[dict[str, Any]]) -> bool:
    if not sections:
        return False
    cursor = 0
    lengths: list[int] = []
    for item in sections:
        end_quote = str(item.get("end_quote") or "").strip()
        section_title = str(item.get("title") or "").strip()
        if not end_quote or len(section_title) < 4:
            return False
        position = text.find(end_quote, cursor)
        if position < 0:
            return False
        end = position + len(end_quote)
        length = end - cursor
        if length <= 0:
            return False
        lengths.append(length)
        cursor = end
    if cursor < len(text) and len(text) - cursor > 220:
        return False
    if len(text) > 2500 and lengths and max(lengths) > max(2500, int(len(text) * 0.56)):
        return False
    return True


def analyze_sections(adapter: ModelAdapter, title: str, text: str, content_type: str) -> list[dict[str, Any]]:
    prompts = [
        f"请按真实主题变化将下面的{content_type}分段，不能漏掉内容，也不要把一个完整主题拆碎。分段数量由内容决定，不设固定上限。每段边界必须落在完整句子，end_quote 必须是该段最后一句的原文逐字片段。输出 JSON 数组，每项包含 title、summary、end_quote。标题：{title}\n原文：\n{text[:60000]}",
        f"请按主题将以下{content_type}分段，不能漏掉内容。输出 JSON 数组，每项包含 title, summary, end_quote。\n\n{text[:30000]}",
    ]
    last_error: Exception | None = None
    for prompt in prompts:
        for _ in range(2):
            try:
                result = adapter.generate_text(prompt, instructions="只输出JSON。", max_output_tokens=2048)
                raw = str(result.text or "").strip()
                if raw.startswith("```"):
                    raw = raw.strip("`")
                    if "\n" in raw:
                        raw = raw.split("\n", 1)[1]
                start_index = min([index for index in (raw.find("["), raw.find("{")) if index >= 0] or [-1])
                if start_index < 0:
                    raise ValueError("section model output did not contain JSON")
                payload = json.loads(raw[start_index:])
                sections = payload.get("sections") if isinstance(payload, dict) else payload
                if not isinstance(sections, list):
                    raise ValueError("section model output is not a list")
                cleaned = [item for item in sections if isinstance(item, dict)]
                if cleaned:
                    if not section_shape_is_valid(text, cleaned):
                        heuristic = fallback_sections(text, preferred_title=title)
                        if heuristic:
                            return heuristic
                    if len(cleaned) == 1 and len(text) > 1500:
                        heuristic = fallback_sections(text, preferred_title=title)
                        if len(heuristic) > 1:
                            return heuristic
                    return cleaned
            except Exception as exc:
                last_error = exc
    heuristic = fallback_sections(text, preferred_title=title)
    if heuristic:
        return heuristic
    raise last_error or ValueError("sectioning failed")


def materialize_sections(text: str, raw_sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = []
    cursor = 0
    for item in raw_sections:
        if not isinstance(item, dict):
            continue
        end_quote = str(item.get("end_quote") or "").strip()
        if not end_quote:
            continue
        position = text.find(end_quote, cursor)
        if position < 0:
            continue
        end = position + len(end_quote)
        if end <= cursor:
            continue
        sections.append({
            "title": str(item.get("title") or f"第 {len(sections) + 1} 节").strip(),
            "summary": str(item.get("summary") or "").strip(),
            "start_offset": cursor,
            "end_offset": end,
            "text": text[cursor:end],
            "end_quote": end_quote,
        })
        cursor = end
    if sections and cursor < len(text):
        sections[-1]["end_offset"] = len(text)
        sections[-1]["text"] = text[sections[-1]["start_offset"]:]
    return sections


def analyze_section_knowledge(adapter: ModelAdapter, section: dict[str, Any], learning_guidance: str = "") -> list[dict[str, Any]]:
    section_text = str(section.get("text") or "").strip()
    if not section_text:
        return []
    prompt = f"""请从下面的章节原文提炼 1-3 张知识卡，只输出 JSON 数组。
每项包含 title、content、open_questions、excerpt。
要求：
- 相似观点必须合并，同一主题只生成一张卡。
- content 必须包含核心结论、机制或方法、证据强度、限制和行动建议。
- open_questions 放 1-2 个继续追问。
- excerpt 必须逐字来自本段原文。
- 忽略商业推广、优惠券、小程序、购买链接和带货话术。
章节标题：{section.get('title') or ''}
章节摘要：{section.get('summary') or ''}
用户学习偏好：{learning_guidance or '暂无明确反馈'}
原文：
{section_text[:12000]}
"""
    last_error: Exception | None = None
    for _ in range(2):
        try:
            result = adapter.generate_text(prompt, instructions="只输出JSON。", max_output_tokens=4096)
            raw = str(result.text or "").strip()
            if raw.startswith("```"):
                raw = raw.strip("`")
                if "\n" in raw:
                    raw = raw.split("\n", 1)[1]
            start_index = min([index for index in (raw.find("["), raw.find("{")) if index >= 0] or [-1])
            if start_index < 0:
                raise ValueError("section knowledge output did not contain JSON")
            payload = json.loads(raw[start_index:])
            items = payload.get("notes") if isinstance(payload, dict) else payload
            if isinstance(items, list) and items:
                return [item for item in items if isinstance(item, dict)]
        except Exception as exc:
            last_error = exc
    if last_error:
        print(f"[section-knowledge-fallback] {section.get('title')}: {type(last_error).__name__}: {last_error}", flush=True)
    first_sentence = split_source_sentences(section_text)[0] if split_source_sentences(section_text) else ""
    return [{
        "title": str(section.get("title") or "章节知识"),
        "content": (str(section.get("summary") or "").strip() + "\n\n本段原文要点：\n" + section_text[:700]).strip(),
        "open_questions": [],
        "excerpt": first_sentence,
    }]


def notes_from_sections(adapter: ModelAdapter, sections: list[dict[str, Any]], learning_guidance: str = "") -> tuple[list[dict[str, Any]], str]:
    notes: list[dict[str, Any]] = []
    seen: set[str] = set()
    merged_by_title: dict[str, dict[str, Any]] = {}
    for section in sections:
        for item in analyze_section_knowledge(adapter, section, learning_guidance):
            title = str(item.get("title") or "").strip()
            content = str(item.get("content") or "").strip()
            key = normalize_note_key(title)
            if not title or not content or is_learning_noise_note(title):
                continue
            questions = item.get("open_questions") if isinstance(item.get("open_questions"), list) else []
            question_lines = [str(question).strip() for question in questions if str(question).strip()]
            if question_lines:
                content = (content + "\n\n进一步追问：\n" + "\n".join(f"- {question}" for question in question_lines)).strip()
            if key in seen:
                existing = merged_by_title[key]
                if content not in str(existing.get("content") or ""):
                    existing["content"] = str(existing.get("content") or "").rstrip() + "\n\n补充：\n" + content
                continue
            note = {
                "title": title,
                "content": content,
                "original_excerpt": str(item.get("excerpt") or "").strip(),
                "source_location": "章节原文",
                "content_form": "conclusion",
                "origin_type": "ai_summary",
                "answer_basis": "归纳",
                "confidence": "medium",
            }
            seen.add(key)
            merged_by_title[key] = note
            notes.append(note)
    summary = "；".join(str(section.get("summary") or "").strip() for section in sections if section.get("summary")).strip()
    return notes, summary[:900]


def infer_exact_excerpt(text: str, title: str, content: str = "") -> str:
    source = str(text or "").strip()
    if not source:
        return ""
    candidates = [item.strip() for item in re.findall(r"[^。！？!?；;\n]+[。！？!?；;]?", source) if len(item.strip()) >= 6]
    if not candidates:
        candidates = [source[:300]]

    def bigrams(value: str) -> set[str]:
        normalized = re.sub(r"[\s\W_]+", "", value or "", flags=re.UNICODE).lower()
        return {normalized[index:index + 2] for index in range(max(0, len(normalized) - 1))}

    title_terms = bigrams(title)
    content_terms = bigrams(content)
    best = ""
    best_score = 0.0
    for candidate in candidates:
        terms = bigrams(candidate)
        title_score = len(title_terms & terms) / max(1, len(title_terms))
        content_score = len(content_terms & terms) / max(1, len(content_terms))
        score = title_score * 3 + content_score
        if score > best_score and source.count(candidate) == 1:
            best = candidate
            best_score = score
    return best if best_score >= 0.08 else ""


def repair_note_excerpts(text: str, notes: list[dict[str, Any]]) -> None:
    for note in notes:
        quote = str(note.get("original_excerpt") or "").strip()
        if quote and text.count(quote) == 1:
            note["original_excerpt"] = quote
            continue
        inferred = infer_exact_excerpt(text, str(note.get("title") or ""), str(note.get("content") or ""))
        if inferred:
            note["original_excerpt"] = inferred


def sections_from_video(analysis: VideoAnalysis) -> list[dict[str, Any]]:
    sections = []
    for chapter in analysis.chapters:
        if not isinstance(chapter, dict):
            continue
        title = str(chapter.get("title") or "").strip()
        end_quote = str(chapter.get("end_quote") or "").strip()
        if not title or not end_quote:
            continue
        sections.append({
            "title": title,
            "summary": str(chapter.get("summary") or "").strip(),
            "end_quote": end_quote,
        })
    return sections


def notes_from_video(analysis: VideoAnalysis) -> list[dict[str, Any]]:
    notes: list[dict[str, Any]] = []
    seen: set[str] = set()

    def append_note(*, title: str, content: str, original_excerpt: str, source_location: str, content_form: str, origin_type: str, answer_basis: str, confidence: str) -> None:
        key = normalize_note_key(title)
        if not title or not content or not key or key in seen or is_learning_noise_note(title):
            return
        seen.add(key)
        notes.append({
            "title": title,
            "content": content,
            "original_excerpt": original_excerpt,
            "source_location": source_location,
            "content_form": content_form,
            "origin_type": origin_type,
            "answer_basis": answer_basis,
            "confidence": confidence,
        })

    if analysis.knowledge_points:
        for point in analysis.knowledge_points[:6]:
            title = str(point.get("concept") or "").strip()
            pieces = [
                str(point.get("definition") or "").strip(),
                str(point.get("method") or "").strip(),
                str(point.get("example") or "").strip(),
            ]
            takeaways = point.get("takeaways") if isinstance(point.get("takeaways"), list) else []
            pieces.extend(str(item).strip() for item in takeaways if str(item).strip())
            content = "\n".join(item for item in pieces if item)
            open_questions = point.get("open_questions") if isinstance(point.get("open_questions"), list) else []
            question_lines = [str(item).strip() for item in open_questions if str(item).strip()]
            if question_lines:
                content = (content + "\n\n进一步追问：\n" + "\n".join(f"- {item}" for item in question_lines)).strip()
            append_note(
                title=title,
                content=content,
                original_excerpt=str(point.get("excerpt") or "").strip(),
                source_location="视频文稿",
                content_form="conclusion",
                origin_type="ai_summary",
                answer_basis="归纳",
                confidence="medium",
            )
    else:
        for point in analysis.key_points[:6]:
            append_note(
                title=str(point.get("title") or "").strip(),
                content=str(point.get("explanation") or "").strip(),
                original_excerpt=str(point.get("excerpt") or "").strip(),
                source_location="视频文稿",
                content_form="conclusion",
                origin_type="material",
                answer_basis="原文归纳",
                confidence="medium",
            )

    return notes


def analyze_article(adapter: ModelAdapter, article: ArticleDocument, learning_guidance: str = "") -> dict[str, Any]:
    prompt = f"""请分析下面的文章，并只输出 JSON 对象。
标题：{article.title}
作者：{article.author or '未知'}
正文：
{article.text[:60000]}

结构：
{{
  "summary": "200-500字中文摘要",
  "keywords": ["3-10个稳定关键词"],
  "insights": [{{"title": "按主题聚合后的知识卡", "content": "核心结论、机制、证据强度、限制与行动建议", "open_questions": ["基于本卡继续追问的问题"], "excerpt": "原文短句"}}],
  "questions": [{{"question": "值得继续研究的问题", "reason": "证据缺口或假设", "ai_answer": "仅依据文章的初步回答或暂无确定答案", "priority": "P1"}}]
}}
规则：只依据文章内容；区分作者观点、事实和你的归纳；关键词使用可复用的上位概念。
同一实体或相似判断只能生成一条 insight，合并定义、方法、案例、证据强弱、限制与行动建议；insights 最多 6 条。
insight.excerpt 必须是原文逐字连续子串，不得改写。
每张 insight 的 open_questions 放 1-2 个继续追问；questions 仅用于分析审计，不生成独立卡片。
商业推广、优惠券、小程序、带货、价格促销和购买渠道不得成为学习结论。
用户学习偏好与历史废弃反馈：
{learning_guidance or '暂无明确反馈，优先生成可验证、可行动的知识。'}"""
    result = adapter.generate_text(prompt, instructions="你是严谨的中文阅读分析助手。只输出 JSON，不编造事实，拒绝广告噪声。", max_output_tokens=8192)
    return parse_json_text(result.text)


def analyze_idea(adapter: ModelAdapter, title: str, content: str, learning_guidance: str = "") -> dict[str, Any]:
    prompt = f"""请整理下面的个人随想，只输出 JSON 对象。
标题：{title}
内容：{content}

结构：
{{
  "summary": "150-300字摘要",
  "keywords": ["3-8个关键词"],
  "insights": [{{"title": "按主题聚合后的知识卡", "content": "核心结论、理由、证据强度、限制与行动建议", "open_questions": ["基于本卡继续追问的问题"], "excerpt": "原意短句"}}],
  "questions": [{{"question": "值得继续追问的问题", "reason": "证据缺口或隐含假设", "ai_answer": "初步回答或暂无确定答案", "priority": "P1"}}]
}}
规则：保留用户原意，区分用户观点与AI延伸，不编造事实，不替用户创建正式Topic。
同一主题或相似判断只生成一条 insight；insights 最多 4 条；每张卡在 open_questions 中附带继续追问，questions 仅用于审计，不生成独立卡片。
用户学习偏好与历史废弃反馈：
{learning_guidance or '暂无明确反馈，优先生成可验证、可行动的知识。'}"""
    result = adapter.generate_text(prompt, instructions="你是严谨的中文思考整理助手。只输出 JSON，不编造事实。", max_output_tokens=4096)
    return parse_json_text(result.text)


def notes_from_document_analysis(analysis: dict[str, Any]) -> list[dict[str, Any]]:
    notes: list[dict[str, Any]] = []
    seen: set[str] = set()

    def append_note(title: str, content: str, excerpt: str, content_form: str, origin_type: str, answer_basis: str, confidence: str) -> None:
        title = str(title or "").strip()
        content = str(content or "").strip()
        key = normalize_note_key(title)
        if not title or not content or not key or key in seen or is_learning_noise_note(title):
            return
        seen.add(key)
        notes.append({
            "title": title,
            "content": content,
            "original_excerpt": str(excerpt or "").strip(),
            "source_location": "正文" if content_form == "conclusion" else "深度问题",
            "content_form": content_form,
            "origin_type": origin_type,
            "answer_basis": answer_basis,
            "confidence": confidence,
        })

    insights = analysis.get("insights") if isinstance(analysis.get("insights"), list) else []
    for item in insights[:6]:
        if not isinstance(item, dict):
            continue
        content = str(item.get("content") or "").strip()
        open_questions = item.get("open_questions") if isinstance(item.get("open_questions"), list) else []
        question_lines = [str(question).strip() for question in open_questions if str(question).strip()]
        if question_lines:
            content = (content + "\n\n进一步追问：\n" + "\n".join(f"- {question}" for question in question_lines)).strip()
        append_note(item.get("title"), content, item.get("excerpt"), "conclusion", "ai_summary", "归纳", "medium")
    return notes


class ApiClient:
    def __init__(self, base_url: str, agent_token: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.agent_token = agent_token
        self.client = httpx.Client(timeout=httpx.Timeout(30.0, read=180.0), follow_redirects=True)

    def close(self) -> None:
        self.client.close()

    def login(self, username: str, password: str) -> None:
        response = self.client.post(f"{self.base_url}/api/auth/login", json={"username": username, "password": password})
        response.raise_for_status()

    def agent_headers(self, device_id: str, claim_token: str | None = None) -> dict[str, str]:
        headers = {"x-agent-token": self.agent_token, "x-device-id": device_id}
        if claim_token:
            headers["x-claim-token"] = claim_token
        return headers

    def list_sources(self) -> list[dict[str, Any]]:
        response = self.client.get(f"{self.base_url}/api/inbox/sources", params={"status": "all", "limit": 500})
        response.raise_for_status()
        return list(response.json().get("items") or [])

    def get_source(self, source_id: str) -> dict[str, Any]:
        response = self.client.get(f"{self.base_url}/api/sources/{source_id}")
        response.raise_for_status()
        return response.json()

    def enqueue_source(self, source_id: str, *, replace_pending: bool = False) -> dict[str, Any]:
        response = self.client.post(f"{self.base_url}/api/sources/{source_id}/process", json={"replace_pending": replace_pending})
        response.raise_for_status()
        return response.json()

    def get_learning_feedback(self, limit: int = 60) -> list[dict[str, Any]]:
        response = self.client.get(f"{self.base_url}/api/learning/feedback", params={"action": "rejected", "limit": limit})
        response.raise_for_status()
        return list(response.json().get("items") or [])

    def get_latest_learning_profile(self) -> dict[str, Any] | None:
        response = self.client.get(f"{self.base_url}/api/learning/profile/latest")
        response.raise_for_status()
        return response.json().get("profile")

    def register(self, device: DeviceIdentity) -> None:
        response = self.client.post(
            f"{self.base_url}/api/agent/devices/register",
            headers=self.agent_headers(device.device_id),
            json={"device_id": device.device_id, "name": device.device_name, "capabilities": ["video", "article", "asr", "model"], "agent_version": "web-agent-1"},
        )
        response.raise_for_status()

    def claim(self, device_id: str) -> dict[str, Any]:
        response = self.client.post(f"{self.base_url}/api/agent/jobs/claim", headers=self.agent_headers(device_id))
        response.raise_for_status()
        return response.json()

    def heartbeat(self, job_id: str, claim_token: str, device_id: str, stage: str, progress: int, checkpoint: dict[str, Any] | None = None) -> None:
        response = self.client.post(
            f"{self.base_url}/api/agent/jobs/{job_id}/heartbeat",
            headers=self.agent_headers(device_id, claim_token),
            json={"stage": stage, "progress": progress, "checkpoint": checkpoint or {}, "extend_seconds": 300},
        )
        response.raise_for_status()

    def complete(self, job_id: str, claim_token: str, device_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        response = self.client.post(f"{self.base_url}/api/agent/jobs/{job_id}/complete", headers=self.agent_headers(device_id, claim_token), json=payload)
        response.raise_for_status()
        return response.json()

    def fail(self, job_id: str, claim_token: str, device_id: str, message: str, retryable: bool) -> dict[str, Any]:
        response = self.client.post(
            f"{self.base_url}/api/agent/jobs/{job_id}/fail",
            headers=self.agent_headers(device_id, claim_token),
            json={"error_message": message[:18000], "retryable": retryable},
        )
        response.raise_for_status()
        return response.json()


def build_learning_guidance(profile: dict[str, Any] | None, feedback: list[dict[str, Any]]) -> str:
    parts: list[str] = []
    if profile and str(profile.get("content") or "").strip():
        parts.append("当前学习画像：\n" + str(profile["content"]).strip())
    recent = []
    for item in feedback[:30]:
        title = str(item.get("note_title") or "").strip()
        reason = str(item.get("reason") or "").strip()
        if reason:
            recent.append(f"- 曾废弃《{title}》：{reason}")
    if recent:
        parts.append("最近被用户明确废弃的内容及原因：\n" + "\n".join(recent))
    return "\n\n".join(parts)


class HeartbeatLoop:
    def __init__(self, api: ApiClient, job_id: str, claim_token: str, device_id: str) -> None:
        self.api = api
        self.job_id = job_id
        self.claim_token = claim_token
        self.device_id = device_id
        self.stage = "starting"
        self.progress = 0
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def update(self, stage: str, progress: int, checkpoint: dict[str, Any] | None = None) -> None:
        with self._lock:
            self.stage = stage
            self.progress = progress
        try:
            self.api.heartbeat(self.job_id, self.claim_token, self.device_id, stage, progress, checkpoint)
        except Exception as exc:
            print(f"[heartbeat] {self.job_id}: {type(exc).__name__}: {exc}", flush=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=3)

    def _run(self) -> None:
        while not self._stop.wait(60):
            with self._lock:
                stage = self.stage
                progress = self.progress
            try:
                self.api.heartbeat(self.job_id, self.claim_token, self.device_id, stage, progress)
            except Exception as exc:
                print(f"[heartbeat] {self.job_id}: {type(exc).__name__}: {exc}", flush=True)


def metadata_from_dict(payload: dict[str, Any]) -> VideoMetadata:
    return VideoMetadata(**payload)


def transcript_from_dict(payload: dict[str, Any]) -> Transcript:
    segments = [TranscriptSegment(**item) for item in payload.get("segments", []) if isinstance(item, dict)]
    return Transcript(text=str(payload.get("text") or ""), segments=segments, source=str(payload.get("source") or ""), language=payload.get("language"))


class JobProcessor:
    def __init__(self, config: AgentAppConfig, adapter: ModelAdapter, api: ApiClient, *, learning_guidance: str = "") -> None:
        self.config = config
        self.adapter = adapter
        self.api = api
        self.learning_guidance = learning_guidance.strip()
        self.media = YtDlpMediaService(cookies_file=config.video.cookies_file)
        self.subtitles = PlatformSubtitleService(self.media, cookies_file=config.video.cookies_file)
        self.asr = create_asr_adapter(config.video)
        self.analyzer = TranscriptAnalyzer(adapter, chunk_chars=config.video.summary_chunk_chars, max_output_tokens=config.video.summary_max_output_tokens, learning_guidance=self.learning_guidance)
        self.extractor = ArticleExtractor()

    def close(self) -> None:
        self.media.close()

    def work_dir(self, job_id: str) -> Path:
        path = self.config.agent.work_root / f"web-{job_id}"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def process_video(self, source: dict[str, Any], job_id: str, heartbeat: HeartbeatLoop) -> dict[str, Any]:
        url = str(source.get("url") or "").strip()
        if not url:
            raise ValueError("视频来源缺少 URL")
        directory = self.work_dir(job_id)
        metadata_path = directory / "metadata.json"
        transcript_path = directory / "transcript.json"
        analysis_path = directory / "analysis.json"
        sections_path = directory / "sections.json"
        existing_text = str(source.get("transcript_text") or "").strip()
        if existing_text:
            heartbeat.update("reuse_transcript", 35)
            metadata = VideoMetadata(
                url=url,
                video_id="",
                title=str(source.get("title") or "视频"),
                platform=str(source.get("platform") or ""),
                duration=0.0,
            )
            transcript = Transcript(
                text=existing_text,
                segments=[TranscriptSegment(start=0.0, end=0.0, text=existing_text)],
                source="existing_text",
            )
        else:
            if metadata_path.exists():
                metadata = metadata_from_dict(json.loads(metadata_path.read_text(encoding="utf-8")))
            else:
                heartbeat.update("video_probe", 10)
                metadata = self.media.probe(url)
                metadata_path.write_text(json.dumps(asdict(metadata), ensure_ascii=False, indent=2), encoding="utf-8")
            if transcript_path.exists():
                transcript = transcript_from_dict(json.loads(transcript_path.read_text(encoding="utf-8")))
            else:
                heartbeat.update("subtitle_fetch", 20)
                transcript = self.subtitles.fetch(metadata)
                if transcript is None:
                    audio_dir = directory / "audio"
                    audio_candidates = sorted(path for path in audio_dir.glob("audio.*") if path.suffix.lower() in {".mp3", ".m4a", ".webm", ".opus", ".wav"})
                    if audio_candidates:
                        audio_path = audio_candidates[0]
                    else:
                        heartbeat.update("audio_download", 30)
                        audio_path = self.media.download_audio(url, audio_dir)
                    heartbeat.update("asr", 45)
                    transcript = self.asr.transcribe(audio_path, duration=metadata.duration)
                transcript_path.write_text(json.dumps(transcript.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        (directory / "transcript.txt").write_text(transcript.text, encoding="utf-8")
        if sections_path.exists():
            sections = json.loads(sections_path.read_text(encoding="utf-8"))
        else:
            heartbeat.update("sectioning", 62)
            sections = analyze_sections(self.adapter, metadata.title, transcript.text, "视频字幕")
            sections_path.write_text(json.dumps(sections, ensure_ascii=False, indent=2), encoding="utf-8")
        materialized = materialize_sections(transcript.text, sections)
        knowledge_path = directory / "section_notes.json"
        if knowledge_path.exists():
            cached = json.loads(knowledge_path.read_text(encoding="utf-8"))
            notes = list(cached.get("notes") or [])
            summary = str(cached.get("summary") or "")
        else:
            heartbeat.update("section_analysis", 70)
            notes, summary = notes_from_sections(self.adapter, materialized, self.learning_guidance)
            knowledge_path.write_text(json.dumps({"notes": notes, "summary": summary}, ensure_ascii=False, indent=2), encoding="utf-8")
        repair_note_excerpts(transcript.text, notes)
        if not notes:
            raise ValueError("AI 分析没有生成可审核笔记")
        return {"summary": summary or "暂无摘要", "source_title": metadata.title, "transcript_text": transcript.text, "notes": notes, "sections": sections, "metadata": {"transcript_source": transcript.source, "note_count": len(notes), "section_count": len(sections), "platform": metadata.platform}}

    def process_article(self, source: dict[str, Any], job_id: str, heartbeat: HeartbeatLoop) -> dict[str, Any]:
        url = str(source.get("url") or "").strip()
        if not url:
            raise ValueError("文章来源缺少 URL")
        directory = self.work_dir(job_id)
        article_path = directory / "article.json"
        analysis_path = directory / "analysis.json"
        sections_path = directory / "sections.json"
        existing_text = str(source.get("transcript_text") or "").strip()
        if existing_text:
            heartbeat.update("reuse_article_text", 15)
            article = ArticleDocument(
                url=url,
                title=str(source.get("title") or "文章"),
                text=existing_text,
                author=str(source.get("author") or ""),
                site=str(source.get("platform") or ""),
                excerpt=existing_text[:500],
            )
        elif article_path.exists():
            article = ArticleDocument(**json.loads(article_path.read_text(encoding="utf-8")))
        else:
            heartbeat.update("article_fetch", 15)
            article = self.extractor.extract(url)
            article_path.write_text(json.dumps(asdict(article), ensure_ascii=False, indent=2), encoding="utf-8")
        if sections_path.exists():
            article_sections = json.loads(sections_path.read_text(encoding="utf-8"))
        else:
            heartbeat.update("article_sectioning", 38)
            article_sections = analyze_sections(self.adapter, article.title, article.text, "文章正文")
            sections_path.write_text(json.dumps(article_sections, ensure_ascii=False, indent=2), encoding="utf-8")
        materialized = materialize_sections(article.text, article_sections)
        knowledge_path = directory / "section_notes.json"
        if knowledge_path.exists():
            cached = json.loads(knowledge_path.read_text(encoding="utf-8"))
            notes = list(cached.get("notes") or [])
            summary = str(cached.get("summary") or "")
        else:
            heartbeat.update("article_section_analysis", 58)
            notes, summary = notes_from_sections(self.adapter, materialized, self.learning_guidance)
            knowledge_path.write_text(json.dumps({"notes": notes, "summary": summary}, ensure_ascii=False, indent=2), encoding="utf-8")
        repair_note_excerpts(article.text, notes)
        if not notes:
            raise ValueError("AI 分析没有生成可审核笔记")
        return {"summary": summary or article.excerpt or "暂无摘要", "source_title": article.title, "transcript_text": article.text, "notes": notes, "sections": article_sections, "metadata": {"note_count": len(notes), "section_count": len(article_sections), "platform": article.site}}

    def process_idea(self, source: dict[str, Any], job_id: str, heartbeat: HeartbeatLoop) -> dict[str, Any]:
        messages = source.get("messages") if isinstance(source.get("messages"), list) else []
        content = "\n".join(str(item.get("content") or "").strip() for item in messages if isinstance(item, dict) and str(item.get("content") or "").strip())
        content = content or str(source.get("raw_content_text") or source.get("summary") or source.get("title") or "").strip()
        if not content:
            raise ValueError("随想来源缺少原始内容")
        directory = self.work_dir(job_id)
        analysis_path = directory / "analysis.json"
        if analysis_path.exists():
            analysis = json.loads(analysis_path.read_text(encoding="utf-8"))
        else:
            heartbeat.update("idea_analysis", 40)
            analysis = analyze_idea(self.adapter, str(source.get("title") or "个人随想"), content, self.learning_guidance)
            analysis_path.write_text(json.dumps(analysis, ensure_ascii=False, indent=2), encoding="utf-8")
        notes = notes_from_document_analysis(analysis)
        if not notes:
            raise ValueError("AI 分析没有生成可审核笔记")
        return {"summary": str(analysis.get("summary") or content[:500]).strip(), "source_title": str(source.get("title") or content[:100]), "transcript_text": content, "notes": notes, "sections": [], "metadata": {"note_count": len(notes), "section_count": 0, "platform": "飞书"}}

def enqueue_remaining(api: ApiClient, sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    enqueued = []
    for source in sources:
        source_id = str(source.get("id") or "")
        source_type = str(source.get("source_type") or "")
        total = int((source.get("counts") or {}).get("total") or 0)
        if not source_id or source_type not in {"video", "article", "idea"} or total > 0:
            continue
        if source.get("user_state") != "pending":
            continue
        if source_type in {"video", "article"} and not str(source.get("url") or "").strip():
            print(f"[enqueue-skip] {source_id} {source_type}: missing url", flush=True)
            continue
        try:
            result = api.enqueue_source(source_id)
            enqueued.append({"source_id": source_id, "source_type": source_type, **result})
            print(f"[enqueue] {source_id} {source_type} -> {result.get('job_id')} reused={result.get('reused')}", flush=True)
        except Exception as exc:
            enqueued.append({"source_id": source_id, "source_type": source_type, "error": f"{type(exc).__name__}: {exc}"})
            print(f"[enqueue-error] {source_id}: {type(exc).__name__}: {exc}", flush=True)
    return enqueued


def main() -> int:
    parser = argparse.ArgumentParser(description="Process Personal AI OS jobs through the local web Agent.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8008")
    parser.add_argument("--config", default=str(ROOT / "config" / "local.json"))
    parser.add_argument("--provider", default="opencode-go")
    parser.add_argument("--max-jobs", type=int, default=100)
    parser.add_argument("--no-enqueue", action="store_true")
    parser.add_argument("--report", default=str(ROOT / "test-results" / "2026-12-05-workflow" / "batch-report.json"))
    args = parser.parse_args()

    load_dotenv()
    settings = get_settings()
    config = AgentAppConfig.from_file(Path(args.config))
    device = DeviceIdentity.load_or_create(config.agent.device_id_path, config.agent.device_name)
    api = ApiClient(args.base_url, settings.agent_api_token)
    report: dict[str, Any] = {"started_at": utc_now(), "base_url": args.base_url, "device_id": device.device_id, "enqueued": [], "jobs": [], "sources_after": None}
    adapter = build_model_adapter(args.provider)
    processor: JobProcessor | None = None
    try:
        api.login(settings.admin_username, settings.admin_password)
        feedback = api.get_learning_feedback()
        profile = api.get_latest_learning_profile()
        learning_guidance = build_learning_guidance(profile, feedback)
        report["learning_guidance"] = {
            "feedback_count": len(feedback),
            "profile_version": profile.get("version") if profile else None,
            "guidance_chars": len(learning_guidance),
        }
        processor = JobProcessor(config, adapter, api, learning_guidance=learning_guidance)
        api.register(device)
        if not args.no_enqueue:
            report["enqueued"] = enqueue_remaining(api, api.list_sources())
        for _ in range(max(0, args.max_jobs)):
            claim = api.claim(device.device_id)
            if not claim.get("claimed"):
                print("[claim] no claimable jobs", flush=True)
                break
            job_id = str(claim["job_id"])
            source_id = str(claim.get("source_id") or "")
            claim_token = str(claim["claim_token"])
            job_type = str(claim["job_type"])
            print(f"[claim] {job_id} {job_type} source={source_id}", flush=True)
            heartbeat = HeartbeatLoop(api, job_id, claim_token, device.device_id)
            heartbeat.start()
            item: dict[str, Any] = {"job_id": job_id, "source_id": source_id, "job_type": job_type, "started_at": utc_now()}
            try:
                heartbeat.update("fetch_source", 5)
                source = api.get_source(source_id)
                if job_type == "parse_video":
                    payload = processor.process_video(source, job_id, heartbeat)
                elif job_type == "parse_article":
                    payload = processor.process_article(source, job_id, heartbeat)
                elif job_type == "parse_idea":
                    payload = processor.process_idea(source, job_id, heartbeat)
                else:
                    raise ValueError(f"unsupported job type: {job_type}")
                heartbeat.update("writeback", 95)
                completed = api.complete(job_id, claim_token, device.device_id, payload)
                item.update({"ok": True, "status": "completed", "note_ids": completed.get("note_ids"), "metadata": payload.get("metadata")})
                print(f"[complete] {job_id}: {len(completed.get('note_ids') or [])} notes", flush=True)
            except Exception as exc:
                error = f"{type(exc).__name__}: {exc}"
                retryable = bool(getattr(exc, "retryable", True))
                item.update({"ok": False, "status": "failed", "error": error, "traceback": traceback.format_exc(limit=8), "retryable": retryable})
                print(f"[failed] {job_id}: {error}", flush=True)
                try:
                    failed = api.fail(job_id, claim_token, device.device_id, error, retryable)
                    item["job_status"] = failed.get("status")
                except Exception as fail_exc:
                    item["fail_error"] = f"{type(fail_exc).__name__}: {fail_exc}"
            finally:
                heartbeat.stop()
                item["finished_at"] = utc_now()
                report["jobs"].append(item)
        sources_after = api.list_sources()
        report["sources_after"] = [
            {
                "id": source.get("id"),
                "title": source.get("title"),
                "source_type": source.get("source_type"),
                "user_state": source.get("user_state"),
                "processing_status": source.get("processing_status"),
                "counts": source.get("counts"),
                "transcript_chars": len(source.get("transcript_text") or ""),
                "summary_chars": len(source.get("summary") or ""),
            }
            for source in sources_after
        ]
        return 0 if all(item.get("ok") for item in report["jobs"]) else 1
    finally:
        report["finished_at"] = utc_now()
        report_path = Path(args.report)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        if processor is not None:
            processor.close()
        api.close()
        print(f"[report] {report_path}", flush=True)


if __name__ == "__main__":
    raise SystemExit(main())