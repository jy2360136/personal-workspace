from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Sequence

from .adapter import (
    ModelAdapterError,
    StaticModelAdapter,
    build_model_adapter,
)
from .agent_jobs import FeishuAgentRepository
from .agent_runner import AgentRunner
from .config import AgentAppConfig
from .device import DeviceIdentity
from .simulation_executor import SimulationExecutor
from .feishu_cli import FeishuCliError, LarkCli
from .sync import FieldMap, SyncConfig, SyncRunner

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "config" / "local.json"


def load_dotenv(path: Path = ROOT / ".env") -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def run_interactive(
    cli: LarkCli,
    args: Sequence[str],
    *,
    input_text: str | None = None,
) -> int:
    completed = subprocess.run(
        [*cli.command_prefix(), *args],
        cwd=cli.root,
        input=input_text,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return completed.returncode


def connect_feishu(*, check_only: bool = False) -> dict[str, Any]:
    cli = LarkCli()
    status = cli.auth_status()
    if cli.user_is_ready():
        return {
            "ok": True,
            "connected": True,
            "message": "Feishu user identity is already ready.",
            "status": _redact_auth(status),
        }

    if check_only:
        return {
            "ok": False,
            "connected": False,
            "message": "Feishu user identity is not ready. Run `phase0-agent connect`.",
            "status": _redact_auth(status),
        }

    app_id = os.environ.get("FEISHU_APP_ID", "").strip()
    app_secret = os.environ.get("FEISHU_APP_SECRET", "").strip()
    has_app = bool(status.get("appId"))
    if not has_app:
        print("未检测到飞书 CLI 应用配置，开始初始化。", flush=True)
        if app_id and app_secret:
            code = run_interactive(
                cli,
                [
                    "config",
                    "init",
                    "--app-id",
                    app_id,
                    "--app-secret-stdin",
                    "--brand",
                    "feishu",
                    "--lang",
                    "zh",
                ],
                input_text=app_secret + "\n",
            )
        else:
            code = run_interactive(cli, ["config", "init", "--new", "--lang", "zh"])
        if code != 0:
            raise FeishuCliError("飞书 CLI 应用配置失败")

    if os.name == "nt":
        cli.run(["config", "set", "dpop", "disabled"], check=False)
    print("请在浏览器或飞书中完成 OAuth 授权。", flush=True)
    code = run_interactive(
        cli,
        ["auth", "login", "--domain", "base,drive,docs"],
    )
    if code != 0:
        raise FeishuCliError("飞书 OAuth 授权失败")

    status = cli.auth_status()
    if not cli.user_is_ready():
        raise FeishuCliError("授权完成后用户身份仍未就绪")
    return {
        "ok": True,
        "connected": True,
        "message": "Feishu CLI connected successfully.",
        "status": _redact_auth(status),
        "doctor": cli.doctor(),
    }


def _redact_auth(status: dict[str, Any]) -> dict[str, Any]:
    identities = status.get("identities", {})
    user = identities.get("user", {}) if isinstance(identities, dict) else {}
    bot = identities.get("bot", {}) if isinstance(identities, dict) else {}
    return {
        "ok": True,
        "appId": status.get("appId"),
        "brand": status.get("brand"),
        "identity": status.get("identity"),
        "user": {
            "status": user.get("status"),
            "tokenStatus": user.get("tokenStatus"),
            "expiresAt": user.get("expiresAt"),
            "refreshExpiresAt": user.get("refreshExpiresAt"),
        },
        "bot": {"status": bot.get("status")},
    }


def build_sync_config(args: argparse.Namespace) -> SyncConfig:
    if args.config:
        config = SyncConfig.from_file(Path(args.config))
    else:
        if not all((args.base_token, args.table_id, args.input_field, args.output_field)):
            raise ValueError(
                "--base-token, --table-id, --input-field and --output-field "
                "are required without --config"
            )
        config = SyncConfig(
            base_token=args.base_token,
            table_id=args.table_id,
            fields=FieldMap(input=args.input_field, output=args.output_field),
        )

    fields = config.fields
    field_data = fields.__dict__.copy()
    for key, value in (
        ("input", args.input_field),
        ("output", args.output_field),
        ("title", args.title_field),
        ("source_url", args.source_url_field),
        ("transcript", args.transcript_field),
        ("status", args.status_field),
        ("pending_status", args.pending_status),
        ("processing_status", args.processing_status),
        ("completed_status", args.completed_status),
        ("failed_status", args.failed_status),
        ("error", args.error_field),
        ("processed_at", args.processed_at_field),
    ):
        if value is not None:
            field_data[key] = value
    return SyncConfig(
        base_token=args.base_token or config.base_token,
        table_id=args.table_id or config.table_id,
        fields=FieldMap(**field_data),
        limit=args.limit or config.limit,
        record_ids=tuple(args.record_id or config.record_ids),
        max_input_chars=config.max_input_chars,
    )


def sync_command(args: argparse.Namespace) -> int:
    load_dotenv()
    config = build_sync_config(args)
    adapter = (
        StaticModelAdapter() if args.dry_run else build_model_adapter(args.provider)
    )
    runner = SyncRunner(config, adapter)
    if args.watch:
        runner.watch(interval_seconds=args.interval, dry_run=args.dry_run)
        return 0
    report = runner.run_once(dry_run=args.dry_run)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report.get("ok") else 1


def doctor_command(args: argparse.Namespace) -> int:
    load_dotenv()
    cli = LarkCli()
    asr_provider = os.environ.get("ASR_PROVIDER", "local-qwen3").strip().lower()
    if os.name == "nt":
        qwen_python_default = ROOT / "data" / "envs" / "qwen3-asr" / "Scripts" / "python.exe"
    else:
        qwen_python_default = ROOT / "data" / "envs" / "qwen3-asr" / "bin" / "python"
    qwen_python = Path(os.environ.get("QWEN3_ASR_PYTHON", str(qwen_python_default)))
    qwen_model = Path(os.environ.get("QWEN3_ASR_MODEL", str(ROOT / "data" / "models" / "Qwen3-ASR-1.7B")))
    local_asr_ready = qwen_python.is_file() and qwen_model.is_dir()
    cloud_asr_ready = bool(os.environ.get("ASR_API_KEY") or os.environ.get("SILICONFLOW_ASR_API_KEY"))
    asr_ready = local_asr_ready if asr_provider in {"local-qwen3", "qwen3", "qwen3-asr"} else cloud_asr_ready
    result: dict[str, Any] = {
        "larkCli": _redact_auth(cli.auth_status()),
        "userReady": cli.user_is_ready(),
        "model": {
            "provider": "opencode-go",
            "apiKeyConfigured": bool(
                os.environ.get("OPENCODE_GO_API_KEY")
                and os.environ.get("OPENCODE_GO_API_KEY") != "replace-me"
            ),
            "baseUrl": os.environ.get(
                "OPENCODE_GO_BASE_URL", "https://opencode.ai/zen/go/v1"
            ),
            "model": os.environ.get(
                "OPENCODE_GO_MODEL", "deepseek-v4.1-flash"
            ),
        },
        "asr": {
            "provider": asr_provider,
            "ready": asr_ready,
            "apiKeyConfigured": cloud_asr_ready,
            "localPython": str(qwen_python),
            "localPythonReady": qwen_python.is_file(),
            "localModel": str(qwen_model),
            "localModelReady": qwen_model.is_dir(),
            "baseUrl": os.environ.get("ASR_BASE_URL", "https://api.siliconflow.cn/v1"),
            "model": os.environ.get("ASR_MODEL", "TeleAI/TeleSpeechASR"),
        },
    }
    if result["userReady"]:
        result["larkDoctor"] = cli.doctor()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["userReady"] and result["model"]["apiKeyConfigured"] and asr_ready else 1

class HybridExecutor:
    def __init__(self, config: AgentAppConfig, provider: str) -> None:
        self._config = config
        self._provider = provider
        self._adapter = None
        self._video_pipeline = None
        self._article_executor = None
        self._research_executor = None
        self._creation_executor = None
        self._review_executor = None
        self._simulation = SimulationExecutor()

    def _model(self):
        if self._adapter is None:
            self._adapter = build_model_adapter(self._provider)
        return self._adapter

    def execute(self, context):
        if context.job.job_type == "视频处理":
            if self._video_pipeline is None:
                from .video.media import YtDlpMediaService
                from .video.pipeline import VideoPipeline

                media = YtDlpMediaService(cookies_file=self._config.video.cookies_file)
                self._video_pipeline = VideoPipeline(
                    config=self._config,
                    model_adapter=self._model(),
                    media=media,
                )
            return self._video_pipeline.execute(context)
        if context.job.job_type == "文章分析":
            if self._article_executor is None:
                from .article_executor import ArticleExecutor

                self._article_executor = ArticleExecutor(self._config, self._model())
            return self._article_executor.execute(context)
        if context.job.job_type == "研究":
            if self._research_executor is None:
                from .research import ResearchExecutor

                self._research_executor = ResearchExecutor(self._config, self._model())
            return self._research_executor.execute(context)
        if context.job.job_type == "创作":
            if self._creation_executor is None:
                from .creation import CreationExecutor

                self._creation_executor = CreationExecutor(self._config, self._model())
            return self._creation_executor.execute(context)
        command = ""
        try:
            payload = json.loads(context.job.input_content)
            command = str(payload.get("command") or "") if isinstance(payload, dict) else ""
        except (json.JSONDecodeError, TypeError):
            command = context.job.input_content.strip()
        if command in {"weekly_report", "monthly_report", "knowledge_gaps", "suggest_topics", "topic_relations", "viewpoint_evolution", "learning_path", "周报", "月报", "知识缺口", "主题建议", "主题关系", "主题关联建议", "观点演变", "观点变化", "学习路径"}:
            if self._review_executor is None:
                from .review import ReviewExecutor

                self._review_executor = ReviewExecutor(self._config, self._model())
            return self._review_executor.execute(context)
        return self._simulation.execute(context)


def _load_agent_config(path: str) -> AgentAppConfig:
    return AgentAppConfig.from_file(Path(path))


def agent_command(args: argparse.Namespace) -> int:
    load_dotenv()
    config = _load_agent_config(args.config)
    device_path = Path(args.device_id_path) if getattr(args, "device_id_path", None) else config.agent.device_id_path
    device = DeviceIdentity.load_or_create(device_path, args.device_name or config.agent.device_name)
    repository = FeishuAgentRepository(config)
    if args.operation == "register":
        repository.register_device(device)
        print(json.dumps({"ok": True, "device_id": device.device_id, "device_name": device.device_name}, ensure_ascii=False, indent=2))
        return 0

    runner = AgentRunner(
        config=config,
        device=device,
        repository=repository,
        executor=HybridExecutor(config, args.provider),
    )
    if args.operation == "once":
        report = runner.run_once()
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report.get("ok") else 1

    interval = max(5, args.interval or config.agent.poll_interval_seconds)
    while True:
        report = runner.run_once()
        print(json.dumps(report, ensure_ascii=False), flush=True)
        if report.get("claimed"):
            continue
        time.sleep(interval)


def job_submit_command(args: argparse.Namespace) -> int:
    load_dotenv()
    config = _load_agent_config(args.config)
    cli = LarkCli()
    job_id = args.job_id or f"job-{uuid.uuid4().hex[:12]}"
    record = {
        "Job ID": job_id,
        "Job Type": [args.job_type],
        "标题": args.title,
        "输入内容": args.input,
        "Status": ["pending"],
        "Priority": args.priority,
        "Claim Count": 0,
        "Progress": 0,
        "Retry Count": 0,
        "Max Retry": args.max_retry,
        "Claim Token": "",
        "Claimed By Device ID": "",
        "Current Stage": "",
        "Checkpoint": "",
        "Error Message": "",
    }
    ids = cli.create_records(base_token=config.base_token, table_id=config.tables.jobs, records=[record])
    print(json.dumps({"ok": True, "job_id": job_id, "record_ids": ids}, ensure_ascii=False, indent=2))
    return 0


def _submit_payload_job(config: AgentAppConfig, *, title: str, job_type: str, payload: dict[str, Any], priority: str = "P1") -> dict[str, Any]:
    job_id = f"phase-{uuid.uuid4().hex[:12]}"
    record = {
        "Job ID": job_id,
        "Job Type": [job_type],
        "标题": title,
        "输入内容": json.dumps(payload, ensure_ascii=False),
        "Status": ["pending"],
        "Priority": priority,
        "Claim Count": 0,
        "Progress": 0,
        "Retry Count": 0,
        "Max Retry": 3,
        "Claim Token": "",
        "Claimed By Device ID": "",
        "Current Stage": "",
        "Checkpoint": "",
        "Error Message": "",
    }
    ids = LarkCli().create_records(base_token=config.base_token, table_id=config.tables.jobs, records=[record], as_identity=config.bot.base_identity)
    return {"ok": True, "job_id": job_id, "record_ids": ids}


def knowledge_command(args: argparse.Namespace) -> int:
    load_dotenv()
    config = _load_agent_config(args.config)
    from .knowledge import KnowledgeService
    from .knowledge_index import KnowledgeIndex

    if args.operation == "index":
        result = KnowledgeIndex(config).rebuild()
    elif args.operation == "search":
        result = {"ok": True, "query": args.query, "results": KnowledgeIndex(config).search(args.query, limit=args.limit)}
    elif args.operation == "promote":
        result = KnowledgeService(config).promote_thought(args.thought_id, topic_name=args.topic_name, topic_type=args.topic_type)
    elif args.operation == "link":
        result = KnowledgeService(config).attach_to_topic(record_type=args.record_type, record_id=args.record_id, topic_id=args.topic_id, relation=args.relation)
    else:
        raise ValueError(f"Unsupported knowledge operation: {args.operation}")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def review_command(args: argparse.Namespace) -> int:
    load_dotenv()
    config = _load_agent_config(args.config)
    if args.operation in {"weekly", "monthly", "gaps", "topics", "relations", "evolution", "path"}:
        command = {"weekly": "weekly_report", "monthly": "monthly_report", "gaps": "knowledge_gaps", "topics": "suggest_topics", "relations": "topic_relations", "evolution": "viewpoint_evolution", "path": "learning_path"}[args.operation]
        title = {"weekly": "周报", "monthly": "月报", "gaps": "知识缺口分析", "topics": "主题建议", "relations": "主题关联建议", "evolution": "观点演变", "path": "学习路径"}[args.operation]
        result = _submit_payload_job(config, title=title, job_type="其他", payload={"command": command, "limit": args.limit}, priority=args.priority)
    else:
        from .adapter import StaticModelAdapter
        from .review import ReviewService

        service = ReviewService(config, StaticModelAdapter(""))
        if args.operation == "due":
            result = {"ok": True, "items": service.due_reviews(limit=args.limit)}
        elif args.operation == "mark":
            result = service.mark_reviewed(args.note_id)
        else:
            raise ValueError(f"Unsupported review operation: {args.operation}")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def research_start_command(args: argparse.Namespace) -> int:
    load_dotenv()
    config = _load_agent_config(args.config)
    payload = {
        "query": args.query,
        "topic_id": args.topic_id or "",
        "question_id": args.question_id or "",
        "urls": args.url or [],
        "limit": args.limit,
    }
    result = _submit_payload_job(config, title=args.title or f"研究：{args.query[:60]}", job_type="研究", payload=payload, priority=args.priority)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def draft_start_command(args: argparse.Namespace) -> int:
    load_dotenv()
    config = _load_agent_config(args.config)
    payload = {
        "title": args.title,
        "content_type": args.content_type,
        "topic_id": args.topic_id or "",
        "question_id": args.question_id or "",
        "evidence_ids": args.evidence_id or [],
        "instruction": args.instruction,
    }
    result = _submit_payload_job(config, title=args.title, job_type="创作", payload=payload, priority=args.priority)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def video_probe_command(args: argparse.Namespace) -> int:
    load_dotenv()
    config = _load_agent_config(args.config)
    from .video.media import YtDlpMediaService
    from .video.subtitles import PlatformSubtitleService

    media = YtDlpMediaService(cookies_file=config.video.cookies_file)
    try:
        metadata = media.probe(args.url)
        subtitle = PlatformSubtitleService(media, cookies_file=config.video.cookies_file).fetch(metadata) if args.with_subtitles else None
        result = {
            "ok": True,
            "video_id": metadata.video_id,
            "title": metadata.title,
            "platform": metadata.platform,
            "uploader": metadata.uploader,
            "duration": metadata.duration,
            "subtitle": {
                "found": bool(subtitle and subtitle.segments),
                "source": subtitle.source if subtitle else None,
                "segments": len(subtitle.segments) if subtitle else 0,
            },
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    finally:
        media.close()


def video_transcribe_command(args: argparse.Namespace) -> int:
    load_dotenv()
    config = _load_agent_config(args.config)
    from .video.asr import create_asr_adapter
    from .video.media import YtDlpMediaService
    from .video.subtitles import PlatformSubtitleService

    media = YtDlpMediaService(cookies_file=config.video.cookies_file)
    output_dir = config.agent.work_root / f"manual-{uuid.uuid4().hex[:10]}"
    output_dir.mkdir(parents=True, exist_ok=True)
    try:
        metadata = media.probe(args.url)
        subtitle = PlatformSubtitleService(media, cookies_file=config.video.cookies_file).fetch(metadata)
        if subtitle:
            transcript = subtitle
        else:
            audio = media.download_audio(metadata.url, output_dir / "audio")
            transcript = create_asr_adapter(config.video).transcribe(audio, duration=metadata.duration)
        output = output_dir / "transcript.json"
        output.write_text(transcript.to_json(), encoding="utf-8")
        print(json.dumps({"ok": True, "source": transcript.source, "segments": len(transcript.segments), "output": str(output)}, ensure_ascii=False, indent=2))
        return 0
    finally:
        media.close()


def feishu_bot_command(args: argparse.Namespace) -> int:
    config = _load_agent_config(args.config)
    from .feishu_bot import FeishuBotListener, build_service, configure_logging

    logger = configure_logging(config.bot.log_path)
    service, _ = build_service(config, provider=args.provider, logger=logger)
    listener = FeishuBotListener(
        config,
        service,
        max_events=args.max_events,
        logger=logger,
    )
    listener.run_forever()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="personal-ai-os",
        description="Pull Feishu Base records, process them with OpenCode Go, and write results back.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    connect = subparsers.add_parser("connect", help="Configure and authorize Feishu CLI")
    connect.add_argument("--check-only", action="store_true")

    doctor = subparsers.add_parser("doctor", help="Check Feishu CLI and model configuration")
    doctor.set_defaults(func=doctor_command)

    for name in ("sync", "watch"):
        command = subparsers.add_parser(
            name,
            help="Process pending Feishu records"
            if name == "sync"
            else "Continuously process pending records",
        )
        command.add_argument("--config", type=Path, default=None)
        command.add_argument("--base-token")
        command.add_argument("--table-id")
        command.add_argument("--input-field", default=None)
        command.add_argument("--output-field", default=None)
        command.add_argument("--title-field")
        command.add_argument("--source-url-field")
        command.add_argument("--transcript-field")
        command.add_argument("--status-field")
        command.add_argument("--pending-status")
        command.add_argument("--processing-status")
        command.add_argument("--completed-status")
        command.add_argument("--failed-status")
        command.add_argument("--error-field")
        command.add_argument("--processed-at-field")
        command.add_argument("--limit", type=int)
        command.add_argument("--record-id", action="append")
        command.add_argument(
            "--provider",
            default=os.environ.get("LOCAL_AGENT_MODEL_PROVIDER", "opencode-go"),
        )
        command.add_argument("--dry-run", action="store_true")
        command.add_argument("--watch", action="store_true")
        command.add_argument("--interval", type=int, default=60)
        command.set_defaults(func=sync_command, watch=(name == "watch"))

    agent = subparsers.add_parser("agent", help="Register or run the Local Agent")
    agent_sub = agent.add_subparsers(dest="operation", required=True)
    for operation in ("register", "once", "run"):
        command = agent_sub.add_parser(operation)
        command.add_argument("--config", default=str(DEFAULT_CONFIG))
        command.add_argument("--device-name")
        command.add_argument("--device-id-path")
        command.add_argument("--provider", default=os.environ.get("LOCAL_AGENT_MODEL_PROVIDER", "opencode-go"))
        if operation == "run":
            command.add_argument("--interval", type=int, default=0)
        command.set_defaults(func=agent_command)

    job = subparsers.add_parser("job", help="Create and inspect Agent Jobs")
    job_sub = job.add_subparsers(dest="operation", required=True)
    submit = job_sub.add_parser("submit")
    submit.add_argument("--config", default=str(DEFAULT_CONFIG))
    submit.add_argument("--title", required=True)
    submit.add_argument("--input", required=True)
    submit.add_argument("--job-type", default="其他")
    submit.add_argument("--priority", default="P2")
    submit.add_argument("--max-retry", type=int, default=3)
    submit.add_argument("--job-id")
    submit.set_defaults(func=job_submit_command)

    bot = subparsers.add_parser("bot", help="Run the Feishu direct-message bot")
    bot_sub = bot.add_subparsers(dest="operation", required=True)
    run_bot = bot_sub.add_parser("run")
    run_bot.add_argument("--config", default=str(DEFAULT_CONFIG))
    run_bot.add_argument("--provider", default=os.environ.get("LOCAL_AGENT_MODEL_PROVIDER", "opencode-go"))
    run_bot.add_argument("--max-events", type=int, default=0)
    run_bot.set_defaults(func=feishu_bot_command)

    knowledge = subparsers.add_parser("knowledge", help="Knowledge, topic, relation, and search tools")
    knowledge_sub = knowledge.add_subparsers(dest="operation", required=True)
    knowledge_index = knowledge_sub.add_parser("index")
    knowledge_index.add_argument("--config", default=str(DEFAULT_CONFIG))
    knowledge_index.set_defaults(func=knowledge_command)
    knowledge_search = knowledge_sub.add_parser("search")
    knowledge_search.add_argument("--config", default=str(DEFAULT_CONFIG))
    knowledge_search.add_argument("--query", required=True)
    knowledge_search.add_argument("--limit", type=int, default=10)
    knowledge_search.set_defaults(func=knowledge_command)
    knowledge_promote = knowledge_sub.add_parser("promote")
    knowledge_promote.add_argument("--config", default=str(DEFAULT_CONFIG))
    knowledge_promote.add_argument("--thought-id", required=True)
    knowledge_promote.add_argument("--topic-name", default="")
    knowledge_promote.add_argument("--topic-type", default="研究主题")
    knowledge_promote.set_defaults(func=knowledge_command)
    knowledge_link = knowledge_sub.add_parser("link")
    knowledge_link.add_argument("--config", default=str(DEFAULT_CONFIG))
    knowledge_link.add_argument("--record-type", required=True, choices=["source", "note", "thought", "question", "evidence", "draft"])
    knowledge_link.add_argument("--record-id", required=True)
    knowledge_link.add_argument("--topic-id", required=True)
    knowledge_link.add_argument("--relation", default="related_to")
    knowledge_link.set_defaults(func=knowledge_command)

    review = subparsers.add_parser("review", help="Weekly/monthly reviews, gaps, topics, and spaced repetition")
    review_sub = review.add_subparsers(dest="operation", required=True)
    for operation in ("weekly", "monthly", "gaps", "topics", "relations", "evolution", "path"):
        command = review_sub.add_parser(operation)
        command.add_argument("--config", default=str(DEFAULT_CONFIG))
        command.add_argument("--limit", type=int, default=10)
        command.add_argument("--priority", default="P1")
        command.set_defaults(func=review_command)
    review_due = review_sub.add_parser("due")
    review_due.add_argument("--config", default=str(DEFAULT_CONFIG))
    review_due.add_argument("--limit", type=int, default=50)
    review_due.set_defaults(func=review_command)
    review_mark = review_sub.add_parser("mark")
    review_mark.add_argument("--config", default=str(DEFAULT_CONFIG))
    review_mark.add_argument("--note-id", required=True)
    review_mark.set_defaults(func=review_command)

    research = subparsers.add_parser("research", help="Research job tools")
    research_sub = research.add_subparsers(dest="operation", required=True)
    research_start = research_sub.add_parser("start")
    research_start.add_argument("--config", default=str(DEFAULT_CONFIG))
    research_start.add_argument("--query", required=True)
    research_start.add_argument("--title", default="")
    research_start.add_argument("--topic-id", default="")
    research_start.add_argument("--question-id", default="")
    research_start.add_argument("--url", action="append")
    research_start.add_argument("--limit", type=int, default=5)
    research_start.add_argument("--priority", default="P1")
    research_start.set_defaults(func=research_start_command)

    draft = subparsers.add_parser("draft", help="Creation job tools")
    draft_sub = draft.add_subparsers(dest="operation", required=True)
    draft_start = draft_sub.add_parser("start")
    draft_start.add_argument("--config", default=str(DEFAULT_CONFIG))
    draft_start.add_argument("--title", required=True)
    draft_start.add_argument("--content-type", default="文章")
    draft_start.add_argument("--topic-id", default="")
    draft_start.add_argument("--question-id", default="")
    draft_start.add_argument("--evidence-id", action="append")
    draft_start.add_argument("--instruction", default="")
    draft_start.add_argument("--priority", default="P1")
    draft_start.set_defaults(func=draft_start_command)

    video = subparsers.add_parser("video", help="Video probe and transcription tools")
    video_sub = video.add_subparsers(dest="operation", required=True)
    probe = video_sub.add_parser("probe")
    probe.add_argument("--config", default=str(DEFAULT_CONFIG))
    probe.add_argument("--url", required=True)
    probe.add_argument("--with-subtitles", action="store_true")
    probe.set_defaults(func=video_probe_command)
    transcribe = video_sub.add_parser("transcribe")
    transcribe.add_argument("--config", default=str(DEFAULT_CONFIG))
    transcribe.add_argument("--url", required=True)
    transcribe.set_defaults(func=video_transcribe_command)

    return parser


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "connect":
            result = connect_feishu(check_only=args.check_only)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result.get("ok") else 1
        return int(args.func(args))
    except (FeishuCliError, ModelAdapterError, ValueError, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())






