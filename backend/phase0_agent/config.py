from __future__ import annotations

import json
import os
import socket
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]


def _default_qwen3_python() -> str:
    if os.name == "nt":
        return str(ROOT / "data" / "envs" / "qwen3-asr" / "Scripts" / "python.exe")
    return str(ROOT / "data" / "envs" / "qwen3-asr" / "bin" / "python")


@dataclass(frozen=True)
class AgentTables:
    jobs: str = "Agent Jobs"
    devices: str = "Agent Devices"
    sources: str = "Sources"
    knowledge_cards: str = "知识卡片"
    notes: str = "Notes"
    questions: str = "Questions"
    inbox: str = "Inbox"
    thoughts: str = "Thoughts"
    topics: str = "Topics"
    evidence: str = "Evidence"
    drafts: str = "Drafts"
    knowledge_links: str = "Knowledge Links"
    reviews: str = "Reviews"
    workbench_inbox: str = "收集箱"
    keyword_stats: str = "关键词词云"
    workbench_topics: str = "主题工作台"
    workbench_topic_items: str = "主题深入"
    workbench_drafts: str = "创作发布"


@dataclass(frozen=True)
class AgentRuntimeSettings:
    device_name: str = field(default_factory=lambda: socket.gethostname())
    device_id_path: Path = ROOT / "config" / "device.local.json"
    work_root: Path = ROOT / "data" / "jobs"
    poll_interval_seconds: int = 15
    heartbeat_interval_seconds: int = 30
    lease_ttl_seconds: int = 120
    max_concurrent_jobs: int = 1
    checkpoint_version: str = "1"


@dataclass(frozen=True)
class VideoSettings:
    prefer_platform_subtitles: bool = True
    subtitle_languages: tuple[str, ...] = (
        "zh-Hans",
        "zh-CN",
        "zh",
        "zh-Hant",
        "en",
        "en-US",
    )
    asr_provider: str = "local-qwen3"
    asr_base_url: str = "https://api.siliconflow.cn/v1"
    asr_model: str = "TeleAI/TeleSpeechASR"
    asr_chunk_seconds: int = 1800
    asr_concurrency: int = 1
    asr_timeout_seconds: int = 600
    asr_target_chunk_seconds: int = 180
    asr_max_chunk_seconds: int = 240
    asr_overlap_seconds: float = 2.0
    asr_context_chars: int = 120
    asr_energy_scan_seconds: float = 8.0
    asr_memory_fraction: float = 0.88
    asr_max_new_tokens: int = 4096
    qwen3_asr_python: str = field(default_factory=_default_qwen3_python)
    qwen3_asr_model_path: str = str(ROOT / "data" / "models" / "Qwen3-ASR-1.7B")
    qwen3_asr_worker_script: str = str(ROOT / "backend" / "phase0_agent" / "video" / "qwen3_worker.py")
    summary_chunk_chars: int = 12000
    summary_max_output_tokens: int = 8192
    cookies_file: str | None = None




@dataclass(frozen=True)
class FeishuBotSettings:
    event_key: str = "im.message.receive_v1"
    allowed_sender_ids: tuple[str, ...] = ()
    allow_group_messages: bool = False
    reply_enabled: bool = True
    base_identity: str = "bot"
    classify_text_with_model: bool = True
    state_path: Path = ROOT / "config" / "feishu-bot-state.local.json"
    log_path: Path = ROOT / "logs" / "feishu-bot.log"
    backend_url: str = field(default_factory=lambda: os.environ.get("PERSONAL_AI_OS_BACKEND_URL", "").strip())
    agent_api_token: str = field(default_factory=lambda: os.environ.get("PERSONAL_AI_OS_AGENT_API_TOKEN", "").strip())

@dataclass(frozen=True)
class AgentAppConfig:
    base_token: str
    tables: AgentTables
    agent: AgentRuntimeSettings
    video: VideoSettings
    bot: FeishuBotSettings

    @classmethod
    def from_file(cls, path: Path) -> "AgentAppConfig":
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("agent config must be a JSON object")
        base_token = data.get("base_token")
        if not isinstance(base_token, str) or not base_token:
            raise ValueError("base_token is required")

        tables = _parse_tables(data.get("tables"))
        agent = _parse_agent(data.get("agent"))
        video = _parse_video(data.get("video"))
        bot = _parse_bot(data.get("bot"))
        return cls(base_token=base_token, tables=tables, agent=agent, video=video, bot=bot)


def _parse_tables(value: Any) -> AgentTables:
    if value is None:
        return AgentTables()
    if not isinstance(value, dict):
        raise ValueError("tables must be an object")
    defaults = AgentTables()
    return AgentTables(
        jobs=str(value.get("jobs") or defaults.jobs),
        devices=str(value.get("devices") or defaults.devices),
        sources=str(value.get("sources") or defaults.sources),
        knowledge_cards=str(value.get("knowledge_cards") or defaults.knowledge_cards),
        notes=str(value.get("notes") or defaults.notes),
        questions=str(value.get("questions") or defaults.questions),
        inbox=str(value.get("inbox") or defaults.inbox),
        thoughts=str(value.get("thoughts") or defaults.thoughts),
        topics=str(value.get("topics") or defaults.topics),
        evidence=str(value.get("evidence") or defaults.evidence),
        drafts=str(value.get("drafts") or defaults.drafts),
        knowledge_links=str(value.get("knowledge_links") or defaults.knowledge_links),
        reviews=str(value.get("reviews") or defaults.reviews),
        workbench_inbox=str(value.get("workbench_inbox") or defaults.workbench_inbox),
        keyword_stats=str(value.get("keyword_stats") or defaults.keyword_stats),
        workbench_topics=str(value.get("workbench_topics") or defaults.workbench_topics),
        workbench_topic_items=str(value.get("workbench_topic_items") or defaults.workbench_topic_items),
        workbench_drafts=str(value.get("workbench_drafts") or defaults.workbench_drafts),
    )


def _parse_agent(value: Any) -> AgentRuntimeSettings:
    if value is None:
        return AgentRuntimeSettings()
    if not isinstance(value, dict):
        raise ValueError("agent must be an object")
    defaults = AgentRuntimeSettings()
    work_root = Path(str(value.get("work_root") or defaults.work_root))
    device_id_path = Path(str(value.get("device_id_path") or defaults.device_id_path))
    if not work_root.is_absolute():
        work_root = ROOT / work_root
    if not device_id_path.is_absolute():
        device_id_path = ROOT / device_id_path
    return AgentRuntimeSettings(
        device_name=str(value.get("device_name") or defaults.device_name),
        device_id_path=device_id_path,
        work_root=work_root,
        poll_interval_seconds=max(5, int(value.get("poll_interval_seconds") or defaults.poll_interval_seconds)),
        heartbeat_interval_seconds=max(5, int(value.get("heartbeat_interval_seconds") or defaults.heartbeat_interval_seconds)),
        lease_ttl_seconds=max(30, int(value.get("lease_ttl_seconds") or defaults.lease_ttl_seconds)),
        max_concurrent_jobs=max(1, int(value.get("max_concurrent_jobs") or 1)),
        checkpoint_version=str(value.get("checkpoint_version") or defaults.checkpoint_version),
    )


def _parse_video(value: Any) -> VideoSettings:
    if value is None:
        return VideoSettings()
    if not isinstance(value, dict):
        raise ValueError("video must be an object")
    defaults = VideoSettings()
    languages = value.get("subtitle_languages")
    parsed_languages = (
        tuple(str(item) for item in languages if item)
        if isinstance(languages, list)
        else defaults.subtitle_languages
    )
    target_chunk_seconds = (
        os.environ.get("ASR_TARGET_CHUNK_SECONDS")
        or value.get("asr_target_chunk_seconds")
        or defaults.asr_target_chunk_seconds
    )
    max_chunk_seconds = (
        os.environ.get("ASR_MAX_CHUNK_SECONDS")
        or value.get("asr_max_chunk_seconds")
        or defaults.asr_max_chunk_seconds
    )
    overlap_seconds = (
        os.environ.get("ASR_OVERLAP_SECONDS")
        or value.get("asr_overlap_seconds", defaults.asr_overlap_seconds)
    )
    context_chars = (
        os.environ.get("ASR_CONTEXT_CHARS")
        or value.get("asr_context_chars", defaults.asr_context_chars)
    )
    energy_scan_seconds = (
        os.environ.get("ASR_ENERGY_SCAN_SECONDS")
        or value.get("asr_energy_scan_seconds", defaults.asr_energy_scan_seconds)
    )
    memory_fraction = (
        os.environ.get("ASR_MEMORY_FRACTION")
        or value.get("asr_memory_fraction", defaults.asr_memory_fraction)
    )
    max_new_tokens = (
        os.environ.get("ASR_MAX_NEW_TOKENS")
        or value.get("asr_max_new_tokens")
        or defaults.asr_max_new_tokens
    )
    return VideoSettings(
        prefer_platform_subtitles=bool(value.get("prefer_platform_subtitles", defaults.prefer_platform_subtitles)),
        subtitle_languages=parsed_languages or defaults.subtitle_languages,
        asr_provider=str(os.environ.get("ASR_PROVIDER") or value.get("asr_provider") or defaults.asr_provider),
        asr_base_url=str(value.get("asr_base_url") or defaults.asr_base_url),
        asr_model=str(value.get("asr_model") or defaults.asr_model),
        asr_chunk_seconds=max(30, int(value.get("asr_chunk_seconds") or defaults.asr_chunk_seconds)),
        asr_concurrency=max(1, int(value.get("asr_concurrency") or defaults.asr_concurrency)),
        asr_timeout_seconds=max(30, int(value.get("asr_timeout_seconds") or defaults.asr_timeout_seconds)),
        asr_target_chunk_seconds=max(
            30,
            int(target_chunk_seconds),
        ),
        asr_max_chunk_seconds=max(
            60,
            int(max_chunk_seconds),
        ),
        asr_overlap_seconds=max(
            0.0,
            float(overlap_seconds),
        ),
        asr_context_chars=max(0, int(context_chars)),
        asr_energy_scan_seconds=max(
            0.0,
            float(energy_scan_seconds),
        ),
        asr_memory_fraction=min(
            0.98,
            max(0.5, float(memory_fraction)),
        ),
        asr_max_new_tokens=max(512, int(max_new_tokens)),
        qwen3_asr_python=str(
            os.environ.get("QWEN3_ASR_PYTHON")
            or value.get("qwen3_asr_python")
            or defaults.qwen3_asr_python
        ),
        qwen3_asr_model_path=str(
            os.environ.get("QWEN3_ASR_MODEL")
            or value.get("qwen3_asr_model_path")
            or defaults.qwen3_asr_model_path
        ),
        qwen3_asr_worker_script=str(
            value.get("qwen3_asr_worker_script") or defaults.qwen3_asr_worker_script
        ),
        summary_chunk_chars=max(2000, int(value.get("summary_chunk_chars") or defaults.summary_chunk_chars)),
        summary_max_output_tokens=max(1024, int(value.get("summary_max_output_tokens") or defaults.summary_max_output_tokens)),
        cookies_file=os.environ.get("YTDLP_COOKIES_FILE") or value.get("cookies_file") or None,
    )

def _parse_bot(value: Any) -> FeishuBotSettings:
    defaults = FeishuBotSettings()
    if value is None:
        value = {}
    if not isinstance(value, dict):
        raise ValueError("bot must be an object")
    env_senders = os.environ.get("FEISHU_BOT_ALLOWED_SENDERS", "")
    configured_senders = value.get("allowed_sender_ids")
    if env_senders.strip():
        senders = tuple(item.strip() for item in env_senders.split(",") if item.strip())
    elif isinstance(configured_senders, list):
        senders = tuple(str(item).strip() for item in configured_senders if str(item).strip())
    else:
        senders = defaults.allowed_sender_ids
    state_path = Path(str(value.get("state_path") or defaults.state_path))
    log_path = Path(str(value.get("log_path") or defaults.log_path))
    if not state_path.is_absolute():
        state_path = ROOT / state_path
    if not log_path.is_absolute():
        log_path = ROOT / log_path
    return FeishuBotSettings(
        event_key=str(value.get("event_key") or defaults.event_key),
        allowed_sender_ids=senders,
        allow_group_messages=bool(value.get("allow_group_messages", defaults.allow_group_messages)),
        reply_enabled=bool(value.get("reply_enabled", defaults.reply_enabled)),
        base_identity=str(value.get("base_identity") or defaults.base_identity).strip().lower(),
        classify_text_with_model=bool(
            value.get("classify_text_with_model", defaults.classify_text_with_model)
        ),
        state_path=state_path,
        log_path=log_path,
        backend_url=str(value.get("backend_url") or defaults.backend_url).strip(),
        agent_api_token=str(value.get("agent_api_token") or defaults.agent_api_token).strip(),
    )

