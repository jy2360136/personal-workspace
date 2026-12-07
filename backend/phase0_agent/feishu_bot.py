from __future__ import annotations

import json
import logging
import re
import signal
import subprocess
import threading
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from .adapter import ModelAdapter, ModelAdapterError, build_model_adapter
from .config import AgentAppConfig
from .feishu_cli import FeishuCliError, LarkCli
from .knowledge_cards import KnowledgeCardService
from .sync import FieldMap, RecordProcessor
from .video.media import detect_platform

SHANGHAI = ZoneInfo("Asia/Shanghai")
URL_RE = re.compile(r"https?://[^\s<>()\[\]{}]+", re.IGNORECASE)


@dataclass(frozen=True)
class BotMessage:
    message_id: str
    chat_id: str
    chat_type: str
    sender_id: str
    sender_type: str
    message_type: str
    text: str

    @classmethod
    def from_event(cls, event: Mapping[str, Any]) -> "BotMessage | None":
        message_id = str(event.get("message_id") or event.get("id") or "").strip()
        sender_id = str(event.get("sender_id") or "").strip()
        text = str(event.get("content") or "").strip()
        if not message_id or not sender_id or not text:
            return None
        return cls(
            message_id=message_id,
            chat_id=str(event.get("chat_id") or "").strip(),
            chat_type=str(event.get("chat_type") or "").strip(),
            sender_id=sender_id,
            sender_type=str(event.get("sender_type") or "").strip(),
            message_type=str(event.get("message_type") or "").strip(),
            text=text,
        )


class MessageState:
    def __init__(self, path: Path, limit: int = 500) -> None:
        self.path = path
        self.limit = limit
        self._ids: list[str] = self._load()

    def _load(self) -> list[str]:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        ids = payload.get("message_ids") if isinstance(payload, dict) else None
        return [str(item) for item in ids if str(item).strip()] if isinstance(ids, list) else []

    def seen(self, message_id: str) -> bool:
        return message_id in self._ids

    def mark(self, message_id: str) -> None:
        if message_id in self._ids:
            return
        self._ids.append(message_id)
        self._ids = self._ids[-self.limit :]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(
            json.dumps({"message_ids": self._ids}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary.replace(self.path)


class FeishuBotService:
    """Route Feishu bot DMs into Inbox and Agent Jobs."""

    def __init__(
        self,
        config: AgentAppConfig,
        *,
        model_adapter: ModelAdapter | None = None,
        cli: LarkCli | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self._config = config
        self._cli = cli or LarkCli()
        self._logger = logger or logging.getLogger("feishu-bot")
        self._state = MessageState(config.bot.state_path)
        self._cards = KnowledgeCardService(config, cli=self._cli)
        fields = FieldMap(
            input="原始输入",
            output="处理结果",
            title="标题",
            status="状态",
            pending_status="待处理",
            processing_status="处理中",
            completed_status="已归档",
            failed_status="失败",
        )
        self._processor = (
            RecordProcessor(model_adapter, fields)
            if model_adapter is not None and config.bot.classify_text_with_model
            else None
        )

    def handle_event(self, event: Mapping[str, Any]) -> dict[str, Any]:
        message = BotMessage.from_event(event)
        if message is None:
            return {"ok": True, "status": "ignored", "reason": "empty_message"}
        if self._state.seen(message.message_id):
            return {"ok": True, "status": "ignored", "reason": "duplicate"}
        if message.sender_type and message.sender_type != "user":
            return {"ok": True, "status": "ignored", "reason": "sender_not_user"}
        if message.chat_type != "p2p" and not self._config.bot.allow_group_messages:
            return {"ok": True, "status": "ignored", "reason": "group_disabled"}
        allowed = set(self._config.bot.allowed_sender_ids)
        if allowed and message.sender_id not in allowed:
            self._logger.warning("ignored unauthorized Feishu bot sender %s", message.sender_id)
            return {"ok": True, "status": "ignored", "reason": "sender_not_allowed"}

        try:
            result = self._route(message)
        except Exception as exc:
            self._logger.exception("failed to route Feishu bot message %s", message.message_id)
            self._reply(message, "这条内容收录失败，请查看机器人日志后重试。")
            return {"ok": False, "status": "failed", "error": str(exc)[:500]}
        self._state.mark(message.message_id)
        return result

    def _route(self, message: BotMessage) -> dict[str, Any]:
        command = _parse_bot_command(message.text)
        urls = _extract_urls(message.text)
        video_url = next((url for url in urls if detect_platform(url) in {"bilibili", "youtube"}), "")
        article_url = next((url for url in urls if _is_wechat_article(url)), "")
        title = _title_for(message.text, video_url or article_url)
        platform = detect_platform(video_url) if video_url else "微信公众号" if article_url else "飞书"
        input_type = "视频链接" if video_url else "文章链接" if article_url else "文本" if command else "灵感"
        if self._config.bot.backend_url and not command:
            return self._ingest_to_backend(message, input_type)
        inbox_id = self._create_inbox(
            message,
            title=title,
            input_type=input_type,
            platform=platform,
            status="待处理",
        )
        if video_url:
            job_id = self._create_video_job(message, title, video_url, inbox_id)
            self._archive_inbox_for_job(inbox_id, job_id)
            self._reply(message, f"已收到视频链接，已创建视频处理任务。\n任务 ID：{job_id}")
            return {"ok": True, "status": "video_job_created", "inbox_id": inbox_id, "job_id": job_id}

        if article_url:
            job_id = self._create_article_job(message, title, article_url, inbox_id)
            self._archive_inbox_for_job(inbox_id, job_id)
            self._reply(message, f"已收到微信公众号文章，已创建文章解析任务。\n任务 ID：{job_id}")
            return {"ok": True, "status": "article_job_created", "inbox_id": inbox_id, "job_id": job_id}

        if command:
            job_id = self._create_command_job(command, title, inbox_id)
            self._archive_inbox_for_job(inbox_id, job_id)
            self._reply(message, f"已创建{command['label']}任务。\n任务 ID：{job_id}")
            return {"ok": True, "status": command["status"], "inbox_id": inbox_id, "job_id": job_id}

        if self._processor is None:
            card_ids = self._cards.create_idea_card(title=title, content=message.text, inbox_id=inbox_id)
            self._reply(message, "已收录为灵感，并生成一张待审核知识卡片。")
            return {"ok": True, "status": "inbox_card_created", "inbox_id": inbox_id, "card_ids": card_ids, "ai_processed": False}

        record = {
            "record_id": inbox_id,
            "标题": title,
            "原始输入": message.text,
            "状态": ["待处理"],
        }
        self._cli.batch_update(
            base_token=self._config.base_token,
            table_id=self._config.tables.inbox,
            as_identity=self._config.bot.base_identity,
            updates={inbox_id: {"状态": ["处理中"]}},
        )
        try:
            result = self._processor.process(record)
        except Exception as exc:
            self._cli.batch_update(
                base_token=self._config.base_token,
                table_id=self._config.tables.inbox,
                as_identity=self._config.bot.base_identity,
                updates={inbox_id: {"处理结果": f"处理失败：{str(exc)[:500]}", "状态": ["失败"]}},
            )
            raise
        self._cli.batch_update(
            base_token=self._config.base_token,
            table_id=self._config.tables.inbox,
            as_identity=self._config.bot.base_identity,
            updates={inbox_id: {"处理结果": result.text, "状态": ["已归档"]}},
        )
        card_ids = self._cards.create_idea_card(title=title, content=message.text, inbox_id=inbox_id, ai_summary=result.text)
        preview = result.text[:400].strip()
        self._reply(message, f"已收录并整理，已生成待审核知识卡片。\n\n{preview}")
        return {"ok": True, "status": "inbox_card_created", "inbox_id": inbox_id, "card_ids": card_ids, "ai_processed": True, "output_chars": len(result.text)}

    def _archive_inbox_for_job(self, inbox_id: str, job_id: str) -> None:
        self._cli.batch_update(
            base_token=self._config.base_token,
            table_id=self._config.tables.inbox,
            updates={inbox_id: {"状态": "已归档", "处理任务": job_id}},
            as_identity=self._config.bot.base_identity,
        )

    def _create_command_job(self, command: dict[str, Any], title: str, inbox_id: str) -> str:
        job_id = f"bot-{uuid.uuid4().hex[:12]}"
        now = datetime.now(SHANGHAI).strftime("%Y-%m-%d %H:%M:%S")
        ids = self._cli.create_records(
            base_token=self._config.base_token,
            table_id=self._config.tables.jobs,
            records=[{
                "Job ID": job_id,
                "Job Type": command["job_type"],
                "标题": title,
                "输入内容": json.dumps(command["payload"], ensure_ascii=False),
                "Inbox": inbox_id,
                "Status": "pending",
                "Priority": "P1",
                "Claimed By Device ID": "",
                "Claim Token": "",
                "Claim Count": 0,
                "Current Stage": "queued",
                "Progress": 0,
                "Checkpoint": "",
                "Result Document": "",
                "Error Message": "",
                "Retry Count": 0,
                "Max Retry": 3,
                "Updated At": now,
            }],
            as_identity=self._config.bot.base_identity,
        )
        if not ids:
            raise FeishuCliError("Agent Job creation returned no record ID")
        return job_id


    def _create_article_job(self, message: BotMessage, title: str, url: str, inbox_id: str) -> str:
        job_id = f"bot-{uuid.uuid4().hex[:12]}"
        now = datetime.now(SHANGHAI).strftime("%Y-%m-%d %H:%M:%S")
        ids = self._cli.create_records(
            base_token=self._config.base_token,
            table_id=self._config.tables.jobs,
            as_identity=self._config.bot.base_identity,
            records=[{
                "Job ID": job_id,
                "Job Type": "文章分析",
                "标题": title,
                "输入内容": json.dumps({"url": url, "source": "feishu_bot", "inbox_id": inbox_id}, ensure_ascii=False),
                "Inbox": inbox_id,
                "Status": "pending",
                "Priority": "P1",
                "Claimed By Device ID": "",
                "Claim Token": "",
                "Claim Count": 0,
                "Current Stage": "queued",
                "Progress": 0,
                "Checkpoint": "",
                "Result Document": "",
                "Error Message": "",
                "Retry Count": 0,
                "Max Retry": 3,
                "Updated At": now,
            }],
        )
        if not ids:
            raise FeishuCliError("Article Job creation returned no record ID")
        return job_id

    def _ingest_to_backend(self, message: BotMessage, input_type: str) -> dict[str, Any]:
        url = self._config.bot.backend_url.rstrip("/") + "/api/ingest/feishu"
        payload = json.dumps({"content": message.text, "input_type": "auto", "source_platform": "feishu", "external_message_id": message.message_id, "sender_id": message.sender_id}, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=payload,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "x-agent-token": self._config.bot.agent_api_token,
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                result = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"Personal AI OS ingest failed with HTTP {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise RuntimeError("Personal AI OS ingest request failed") from exc
        source_type = str(result.get("source_type") or "idea")
        if source_type == "video":
            reply = "已收到视频链接，已进入待审核队列。电脑启动后会自动解析。\n"
        elif source_type == "article":
            reply = "已收到文章链接，已进入待审核队列。电脑启动后会自动解析。\n"
        else:
            reply = "已收到灵感，已进入待审核队列。\n"
        self._reply(message, reply)
        return {
            "ok": True,
            "status": "backend_ingested",
            "source_id": result.get("source_id"),
            "message_id": result.get("message_id"),
            "source_type": source_type,
            "input_type": input_type,
        }

    def _create_inbox(
        self,
        message: BotMessage,
        *,
        title: str,
        input_type: str,
        platform: str,
        status: str,
    ) -> str:
        ids = self._cli.create_records(
            base_token=self._config.base_token,
            table_id=self._config.tables.inbox,
            as_identity=self._config.bot.base_identity,
            records=[
                {
                    "标题": title,
                    "输入类型": input_type,
                    "原始输入": message.text,
                    "来源平台": platform,
                    "状态": status,
                    "备注": f"飞书机器人 message_id={message.message_id}",
                }
            ],
        )
        if not ids:
            raise FeishuCliError("Inbox record creation returned no record ID")
        return ids[0]

    def _create_video_job(self, message: BotMessage, title: str, url: str, inbox_id: str) -> str:
        job_id = f"bot-{uuid.uuid4().hex[:12]}"
        now = datetime.now(SHANGHAI).strftime("%Y-%m-%d %H:%M:%S")
        ids = self._cli.create_records(
            base_token=self._config.base_token,
            table_id=self._config.tables.jobs,
            as_identity=self._config.bot.base_identity,
            records=[
                {
                    "Job ID": job_id,
                    "Job Type": "视频处理",
                    "标题": title,
                    "输入内容": json.dumps(
                        {"url": url, "focus": message.text, "source": "feishu_bot"},
                        ensure_ascii=False,
                    ),
                    "Inbox": inbox_id,
                    "Status": "pending",
                    "Priority": "P1",
                    "Claimed By Device ID": "",
                    "Claim Token": "",
                    "Claim Count": 0,
                    "Current Stage": "queued",
                    "Progress": 0,
                    "Checkpoint": "",
                    "Result Document": "",
                    "Error Message": "",
                    "Retry Count": 0,
                    "Max Retry": 3,
                    "Updated At": now,
                }
            ],
        )
        if not ids:
            raise FeishuCliError("Agent Job creation returned no record ID")
        return job_id

    def _reply(self, message: BotMessage, text: str) -> None:
        if not self._config.bot.reply_enabled:
            return
        try:
            self._cli.reply_message(message_id=message.message_id, text=text, as_identity="bot")
        except FeishuCliError as exc:
            self._logger.warning("failed to reply to Feishu message %s: %s", message.message_id, exc)


class FeishuBotListener:
    def __init__(
        self,
        config: AgentAppConfig,
        service: FeishuBotService,
        *,
        cli: LarkCli | None = None,
        max_events: int = 0,
        logger: logging.Logger | None = None,
    ) -> None:
        self._config = config
        self._service = service
        self._cli = cli or LarkCli()
        self._max_events = max(0, max_events)
        self._logger = logger or logging.getLogger("feishu-bot")
        self._stopping = threading.Event()
        self._process: subprocess.Popen[str] | None = None

    def run_forever(self) -> None:
        previous_sigterm = signal.signal(signal.SIGTERM, self._stop)
        if self._config.bot.base_identity == "user":
            keepalive = threading.Thread(target=self._keep_user_token_alive, daemon=True)
            keepalive.start()
        failures = 0
        while not self._stopping.is_set():
            command = [
                *self._cli.command_prefix(),
                "event",
                "consume",
                self._config.bot.event_key,
                "--as",
                "bot",
            ]
            if self._max_events:
                command.extend(["--max-events", str(self._max_events)])
            self._logger.info("starting Feishu event consumer: %s", " ".join(command))
            process = subprocess.Popen(
                command,
                cwd=str(self._cli.root),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self._process = process
            ready = threading.Event()

            def consume_stderr() -> None:
                assert process.stderr is not None
                for line in process.stderr:
                    text = line.rstrip()
                    if text:
                        self._logger.info("event-cli: %s", text)
                    if "[event] ready" in text:
                        ready.set()

            thread = threading.Thread(target=consume_stderr, daemon=True)
            thread.start()
            try:
                if not ready.wait(timeout=30):
                    self._logger.warning("event consumer did not emit ready marker within 30s")
                assert process.stdout is not None
                count = 0
                for line in process.stdout:
                    if self._stopping.is_set():
                        break
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        event = json.loads(line)
                    except json.JSONDecodeError:
                        self._logger.warning("event consumer emitted invalid JSON")
                        continue
                    result = self._service.handle_event(event)
                    self._logger.info("bot event result: %s", json.dumps(result, ensure_ascii=False))
                    count += 1
                    if self._max_events and count >= self._max_events:
                        break
                process.wait(timeout=10)
                if self._max_events and count >= self._max_events:
                    return
                failures = 0 if count else failures + 1
            except KeyboardInterrupt:
                self._logger.info("stopping Feishu bot listener")
                self._stopping.set()
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                return
            except Exception:
                self._logger.exception("Feishu event consumer crashed")
                process.terminate()
                failures += 1
            if failures:
                time.sleep(min(60, 2 ** min(failures, 5)))
        signal.signal(signal.SIGTERM, previous_sigterm)

    def _stop(self, *_args: object) -> None:
        self._stopping.set()
        process = self._process
        if process is not None and process.poll() is None:
            process.terminate()

    def _keep_user_token_alive(self) -> None:
        while not self._stopping.wait(6 * 60 * 60):
            completed = self._cli.run(
                [
                    "base",
                    "+field-list",
                    "--base-token",
                    self._config.base_token,
                    "--table-id",
                    self._config.tables.inbox,
                    "--as",
                    "user",
                    "--json",
                ],
                check=False,
            )
            if completed.returncode != 0:
                self._logger.warning("Feishu user-token keepalive failed")


def build_service(
    config: AgentAppConfig,
    *,
    provider: str = "opencode-go",
    logger: logging.Logger | None = None,
) -> tuple[FeishuBotService, ModelAdapter | None]:
    model_adapter: ModelAdapter | None = None
    if config.bot.classify_text_with_model:
        try:
            model_adapter = build_model_adapter(provider)
        except ModelAdapterError:
            (logger or logging.getLogger("feishu-bot")).warning(
                "OpenCode Go is not configured; bot will store raw Inbox entries without AI processing"
            )
    return FeishuBotService(config, model_adapter=model_adapter, logger=logger), model_adapter


def configure_logging(path: Path) -> logging.Logger:
    path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("feishu-bot")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        handler = logging.FileHandler(path, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        stream = logging.StreamHandler()
        stream.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
        logger.addHandler(stream)
    return logger


def _extract_urls(text: str) -> list[str]:
    return [match.rstrip(".,;，。；！？!?)）]】") for match in URL_RE.findall(text)]


def _parse_bot_command(text: str) -> dict[str, Any] | None:
    source = text.strip()
    for prefix in ("研究：", "研究:"):
        if source.startswith(prefix):
            query = source[len(prefix):].strip()
            return {"label": "研究", "status": "research_job_created", "job_type": "研究", "payload": {"query": query, "urls": _extract_urls(query)}}
    for prefix in ("创作：", "创作:"):
        if source.startswith(prefix):
            instruction = source[len(prefix):].strip()
            return {"label": "创作", "status": "creation_job_created", "job_type": "创作", "payload": {"title": instruction[:80] or "未命名创作", "instruction": instruction, "content_type": "文章"}}
    if source in {"周报", "生成周报"}:
        return {"label": "周报", "status": "review_job_created", "job_type": "其他", "payload": {"command": "weekly_report"}}
    if source in {"月报", "生成月报"}:
        return {"label": "月报", "status": "review_job_created", "job_type": "其他", "payload": {"command": "monthly_report"}}
    if source in {"知识缺口", "分析知识缺口"}:
        return {"label": "知识缺口分析", "status": "review_job_created", "job_type": "其他", "payload": {"command": "knowledge_gaps"}}
    if source in {"主题建议", "建议主题"}:
        return {"label": "主题建议", "status": "review_job_created", "job_type": "其他", "payload": {"command": "suggest_topics"}}
    if source in {"主题关系", "主题关联建议"}:
        return {"label": "主题关联建议", "status": "review_job_created", "job_type": "其他", "payload": {"command": "topic_relations"}}
    if source in {"观点演变", "观点变化"}:
        return {"label": "观点演变", "status": "review_job_created", "job_type": "其他", "payload": {"command": "viewpoint_evolution"}}
    if source in {"学习路径", "推荐学习路径"}:
        return {"label": "学习路径", "status": "review_job_created", "job_type": "其他", "payload": {"command": "learning_path"}}
    return None


def _title_for(text: str, url: str) -> str:
    if url:
        if _is_wechat_article(url):
            return "文章处理 - 微信公众号"
        platform = detect_platform(url)
        return f"视频学习 - {platform} - {url[:80]}"
    single_line = " ".join(text.split())
    return single_line[:48] or "飞书机器人收录"


def _is_wechat_article(url: str) -> bool:
    return urlparse(url).hostname == "mp.weixin.qq.com"



