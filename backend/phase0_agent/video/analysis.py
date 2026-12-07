from __future__ import annotations

import json
from typing import Any

from ..adapter import ModelAdapter
from .models import Transcript, VideoAnalysis, VideoMetadata, format_timestamp

SCHEMA = {
    "one_sentence_summary": "一句话总结",
    "overview": "内容概要",
    "key_points": [{"title": "仅高层作者论点", "explanation": "不得与knowledge_points重复", "source_timestamps": [0.0]}],
    "knowledge_points": [{"concept": "学习实体、概念或判断；相似内容必须合并", "definition": "核心结论和机制", "method": "如何使用或判断", "example": "案例", "takeaways": ["证据强度、限制、可行动建议"], "open_questions": ["基于这张知识卡仍需验证或继续追问的问题"], "source_timestamps": [0.0], "excerpt": "支持该要点的原文短句"}],
    "research_questions": [{"question": "仅用于分析审计，不生成独立审核卡", "reason": "为什么值得研究", "ai_answer": "仅依据原文或明确标注为推理的初步回答", "answer_basis": "原文或归纳或AI推测或无结论", "priority": "P1", "origin": "video_explicit或ai_extension", "source_timestamps": [0.0], "excerpt": "问题对应的原文短句"}],
    "tags": ["标签"],
}


class TranscriptAnalyzer:
    def __init__(self, adapter: ModelAdapter, *, chunk_chars: int = 12000, max_output_tokens: int = 4096, learning_guidance: str = "") -> None:
        self._adapter = adapter
        self._learning_guidance = learning_guidance.strip()
        self._chunk_chars = max(2000, chunk_chars)
        self._max_output_tokens = max(1024, max_output_tokens)

    def analyze(self, metadata: VideoMetadata, transcript: Transcript) -> VideoAnalysis:
        has_timestamps = transcript.source != "local_qwen3_asr"
        if len(transcript.text) <= self._chunk_chars:
            payload = self._generate_json(_analysis_prompt(metadata, transcript.text, transcript.source, has_timestamps, self._learning_guidance))
        else:
            chunk_notes = [
                self._analyze_chunk(index, chunk, has_timestamps=has_timestamps)
                for index, chunk in enumerate(_chunk_transcript(transcript, self._chunk_chars))
            ]
            timestamp_rule = (
                "章节时间必须来自已有内容，不得编造。"
                if has_timestamps
                else "转写没有可靠时间戳，所有章节 start/end 必须返回 0，不得编造时间。"
            )
            prompt = f"""下面是视频《{metadata.title}》分段分析结果。请合并重复观点，生成最终结构化分析。
只使用分段分析中的事实；{timestamp_rule}输出完整 JSON 对象。
目标结构：{json.dumps(SCHEMA, ensure_ascii=False)}
用户学习偏好与历史反馈（必须遵守）：
{self._learning_guidance or "暂无明确反馈，优先生成可验证、可行动的知识。"}
强制规则：
- knowledge_points 是学习卡片唯一主来源，相似观点、同一实体或同一判断必须合并，不能拆成多张卡。
- 每张 knowledge_point 必须合并核心结论、机制、例子、证据强弱、限制、行动建议，并在 open_questions 中放入 1-2 个继续追问。
- 短视频目标 3-5 张知识卡，长视频最多 8 张；不得为了数量拆碎同一主题。
- research_questions 仅用于分析审计，不得作为独立审核卡。
- 商业推广、优惠券、小程序、带货口播、价格促销、购买渠道等元信息不得成为学习要点。
- knowledge_points.excerpt 必须是原文中的逐字连续子串，不得改写、概括或补标点。
- key_points 只保留不重复于 knowledge_points 的高层作者论点。
分段分析：{json.dumps(chunk_notes, ensure_ascii=False)}
"""
            payload = self._generate_json(prompt)
        return _coerce_analysis(payload)

    def _analyze_chunk(self, index: int, chunk: list[Any], *, has_timestamps: bool) -> dict[str, Any]:
        start = chunk[0].start if chunk else 0.0
        end = chunk[-1].end if chunk else 0.0
        if has_timestamps:
            text = "\n".join(f"[{format_timestamp(item.start)}] {item.text}" for item in chunk)
            time_instruction = f"时间范围 {format_timestamp(start)} - {format_timestamp(end)}；时间戳必须来自文本。"
        else:
            text = "\n".join(item.text for item in chunk)
            time_instruction = "转写没有可靠时间戳，章节 start/end 必须返回 0。"
        prompt = f"""这是视频转写片段。{time_instruction}
提取 key_points、knowledge_points、research_questions，返回 JSON 对象。
同一实体/概念只提取一次；knowledge_points 必须包含 open_questions；knowledge_points.excerpt 必须逐字来自片段原文；忽略商业推广、优惠券、小程序、购买链接和带货话术。
{text}
"""
        payload = self._generate_json(prompt)
        payload["chunk_range"] = {"start": start, "end": end, "index": index}
        return payload

    def _generate_json(self, prompt: str) -> dict[str, Any]:
        result = self._adapter.generate_text(prompt, instructions="你是严谨的视频学习分析助手。只输出 JSON，不要输出 Markdown 代码块。", max_output_tokens=self._max_output_tokens)
        parsed = _extract_json(result.text)
        if parsed is not None:
            return parsed
        repaired = self._adapter.generate_text(f"请把下面内容修复为合法 JSON 对象，只输出 JSON：\n{result.text}", max_output_tokens=self._max_output_tokens)
        parsed = _extract_json(repaired.text)
        if parsed is None:
            raise ValueError("model output is not valid JSON after repair")
        return parsed


def render_analysis_markdown(metadata: VideoMetadata, transcript: Transcript, analysis: VideoAnalysis) -> str:
    has_timestamps = transcript.source != "local_qwen3_asr"
    lines = [f"# {metadata.title}", "", "## 视频信息", f"- 平台：{metadata.platform}", f"- 作者：{metadata.uploader or '未知'}", f"- 时长：{format_timestamp(metadata.duration)}", f"- 链接：{metadata.url}", f"- 转写来源：{transcript.source}", "", "## 一句话总结", analysis.one_sentence_summary or "暂无", "", "## 内容概要", analysis.overview or "暂无", "", "## 章节目录"]
    for chapter in analysis.chapters:
        title = chapter.get('title') or '未命名章节'
        if has_timestamps:
            lines.append(f"### {title} [{_timestamp_from_value(chapter.get('start'))} - {_timestamp_from_value(chapter.get('end'))}]")
        else:
            lines.append(f"### {title}")
        lines.append(str(chapter.get("summary") or ""))
        for point in _string_list(chapter.get("key_points")):
            lines.append(f"- {point}")
        lines.append("")
    lines.extend(["## 核心论点", ""])
    for point in analysis.key_points:
        lines.append(f"- **{point.get('title') or '观点'}**：{point.get('explanation') or ''}")
    if not analysis.key_points:
        lines.append("- 暂无")
    lines.extend(["", "## 关键知识点", ""])
    for point in analysis.knowledge_points:
        lines.append(f"### {point.get('concept') or '知识点'}")
        if point.get("definition"):
            lines.append(f"- 定义：{point['definition']}")
        if point.get("method"):
            lines.append(f"- 方法：{point['method']}")
        if point.get("example"):
            lines.append(f"- 案例：{point['example']}")
        for takeaway in _string_list(point.get("takeaways")):
            lines.append(f"- 可迁移经验：{takeaway}")
        lines.append("")
    lines.extend(["## 待研究问题", ""])
    for question in analysis.research_questions:
        lines.append(f"- **{question.get('priority') or 'P2'}** {question.get('question') or ''}")
        if question.get("reason"):
            lines.append(f"  - 原因：{question['reason']}")
    if not analysis.research_questions:
        lines.append("- 暂无")
    if analysis.tags:
        lines.extend(["", "## 标签", "", ", ".join(analysis.tags)])
    transcript_note = (
        "完整带时间戳转写保存在随附转写文档中。"
        if has_timestamps
        else "当前转写来自本地 Qwen3-ASR，只保留纯净文稿，不提供可靠时间戳。"
    )
    lines.extend(["", "## 转写说明", "", transcript_note])
    return "\n".join(lines).strip() + "\n"


def _analysis_prompt(metadata: VideoMetadata, text: str, source: str, has_timestamps: bool, learning_guidance: str = "") -> str:
    timestamp_rule = (
        "章节时间必须来自转写时间戳。"
        if has_timestamps
        else "转写没有可靠时间戳，所有章节 start/end 必须返回 0，不得编造时间。"
    )
    return f"""请分析视频《{metadata.title}》的转写文本，返回 JSON 对象。
必须使用下面结构：{json.dumps(SCHEMA, ensure_ascii=False)}
规则：只依据转写事实；{timestamp_rule}区分作者观点、事实和你的归纳；问题必须具体。research_questions 必须标记 origin：视频中原话明确提出选择 video_explicit，由你基于内容延伸选择 ai_extension，不得把 AI 延伸冒充视频原问题。每个 research_question 必须先给一个 ai_answer；无足够依据时写“暂无确定答案”，answer_basis 写“无结论”。不得编造。

学习卡片规则：
- knowledge_points 是学习卡片唯一主来源；相似结论、同一实体或同一判断只生成一张卡，合并核心结论、机制、例子、证据强度、限制和行动建议。
- 每张卡必须在 open_questions 中附带 1-2 个继续追问；疑问不生成独立卡片。
- 信息密度决定数量：短视频 3-5 张，长视频最多 8 张；严禁把一个观点的背景、机制、例子、问题拆成多张卡。
- research_questions 仅保留为分析审计数据，不得等待用户审核成独立卡片。
- 每个 knowledge_point 的 excerpt 必须是原文逐字连续子串。
- key_points 最多 4 条，只保留不与 knowledge_points 重复的高层作者论点。
- 商业推广、优惠券、小程序、带货、价格促销、购买渠道和广告说明属于噪声，不得成为 knowledge_points 或 research_questions。

用户学习偏好与历史废弃反馈（必须遵守）：
{learning_guidance or "暂无明确反馈，优先生成可验证、可行动的知识。"}

转写来源：{source}
转写文本：
{text}
"""


def _chunk_transcript(transcript: Transcript, max_chars: int) -> list[list[Any]]:
    chunks: list[list[Any]] = []
    current: list[Any] = []
    size = 0
    for segment in transcript.segments:
        item_size = len(segment.text) + 20
        if current and size + item_size > max_chars:
            overlap = current[-2:] if len(current) > 2 else []
            chunks.append(current)
            current = list(overlap)
            size = sum(len(item.text) + 20 for item in current)
        current.append(segment)
        size += item_size
    if current:
        chunks.append(current)
    return chunks


def _extract_json(text: str) -> dict[str, Any] | None:
    value = str(text or "").strip()
    if value.startswith("```"):
        value = value.strip("`")
        if "\n" in value:
            value = value.split("\n", 1)[1]
    start = value.find("{")
    end = value.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        payload = json.loads(value[start:end + 1])
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def _coerce_analysis(payload: dict[str, Any]) -> VideoAnalysis:
    return VideoAnalysis(
        one_sentence_summary=str(payload.get("one_sentence_summary") or ""),
        overview=str(payload.get("overview") or ""),
        chapters=_dict_list(payload.get("chapters")),
        key_points=_dict_list(payload.get("key_points")),
        knowledge_points=_dict_list(payload.get("knowledge_points")),
        research_questions=_dict_list(payload.get("research_questions")),
        tags=_string_list(payload.get("tags")),
        raw=payload,
    )


def _dict_list(value: Any) -> list[dict[str, Any]]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _string_list(value: Any) -> list[str]:
    return [str(item).strip() for item in value if str(item).strip()] if isinstance(value, list) else []


def _timestamp_from_value(value: Any) -> str:
    try:
        return format_timestamp(float(value))
    except (TypeError, ValueError):
        return "时间未知"
