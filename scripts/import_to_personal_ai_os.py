from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from personal_ai_os.db import SessionLocal, init_db  # noqa: E402
from personal_ai_os.models import Job, RawMessage, Source, SourceMessage  # noqa: E402
from phase0_agent.config import AgentAppConfig  # noqa: E402
from phase0_agent.feishu_cli import LarkCli  # noqa: E402

URL_RE = re.compile(r"https?://[^\s<>()\[\]{}]+", re.IGNORECASE)


def text(value):
    if value is None:
        return ""
    if isinstance(value, list):
        return " ".join(text(item) for item in value)
    if isinstance(value, dict):
        return str(value.get("text") or value.get("name") or value.get("value") or "")
    return str(value).strip()


def classify(content: str, hint: str = "") -> tuple[str, str, str]:
    url = (URL_RE.findall(content) or [""])[0]
    if hint in {"视频链接", "视频"}:
        kind = "video"
    elif hint in {"文章链接", "文章"}:
        kind = "article"
    elif "bilibili.com" in url or "b23.tv" in url or "youtube.com" in url or "youtu.be" in url:
        kind = "video"
    elif "mp.weixin.qq.com" in url:
        kind = "article"
    else:
        kind = "idea"
    platform = "Bilibili" if "bilibili.com" in url or "b23.tv" in url else "YouTube" if "youtube.com" in url or "youtu.be" in url else "微信公众号" if "mp.weixin.qq.com" in url else "飞书"
    return kind, platform, url


def canonical(kind: str, content: str, url: str) -> str:
    return f"{kind}:{url.rstrip('/')}" if url else f"idea:{content.strip()}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Import current Feishu raw messages and sources into Personal AI OS MariaDB/SQLite.")
    parser.add_argument("--config", default=str(ROOT / "config" / "local.json"))
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    config = AgentAppConfig.from_file(Path(args.config))
    cli = LarkCli()
    inbox = cli.list_records(base_token=config.base_token, table_id=config.tables.inbox, fields=[], limit=2000, as_identity="user")
    sources = cli.list_records(base_token=config.base_token, table_id=config.tables.sources, fields=[], limit=2000, as_identity="user")
    thoughts = cli.list_records(base_token=config.base_token, table_id=config.tables.thoughts, fields=[], limit=2000, as_identity="user")
    plan = {"inbox": len(inbox), "sources": len(sources), "thoughts": len(thoughts)}
    if not args.apply:
        print(plan)
        return 0
    init_db()
    with SessionLocal() as db:
        source_by_key = {item.canonical_key: item for item in db.query(Source).all() if item.canonical_key}
        imported_messages = 0
        imported_sources = 0
        imported_jobs = 0
        for row in inbox:
            content = text(row.get("原始输入")) or text(row.get("标题")) or text(row.get("备注"))
            if not content:
                continue
            kind, platform, url = classify(content, text(row.get("输入类型")))
            key = canonical(kind, content, url)
            existing_msg = db.query(RawMessage).filter(RawMessage.external_message_id == text(row.get("record_id"))).first()
            if not existing_msg:
                existing_msg = RawMessage(external_message_id=text(row.get("record_id")), content=content, input_type=kind, source_platform=platform, processing_status="queued")
                db.add(existing_msg)
                db.flush()
                imported_messages += 1
            source = source_by_key.get(key)
            if not source:
                source = Source(canonical_key=key, title=text(row.get("标题")) or content[:100], source_type=kind, url=url, platform=platform, raw_content_text=content if kind == "idea" else "", processing_status="queued", processing_stage="queued")
                db.add(source)
                db.flush()
                source_by_key[key] = source
                imported_sources += 1
            if not db.query(SourceMessage).filter_by(raw_message_id=existing_msg.id, source_id=source.id).first():
                db.add(SourceMessage(raw_message_id=existing_msg.id, source_id=source.id))
        for row in sources:
            url = text(row.get("原始链接"))
            kind, platform, url = classify(url, text(row.get("来源类型")))
            key = canonical(kind, text(row.get("标题")), url)
            source = source_by_key.get(key)
            if not source:
                source = Source(canonical_key=key, title=text(row.get("标题")), source_type=kind, url=url, platform=platform, author=text(row.get("作者")), summary=text(row.get("摘要")), processing_status="queued", processing_stage="queued")
                db.add(source)
                db.flush()
                source_by_key[key] = source
                imported_sources += 1
            else:
                source.title = source.title or text(row.get("标题"))
                source.summary = source.summary or text(row.get("摘要"))
            job_type = f"parse_{kind}"
            if not db.query(Job).filter(Job.source_id == source.id, Job.job_type == job_type, Job.status.in_(["pending", "claimed", "processing", "retry_pending"])).first():
                db.add(Job(job_type=job_type, status="pending", source_id=source.id, input_json="{}", priority="P1"))
                imported_jobs += 1
        db.commit()
    print({"imported_messages": imported_messages, "imported_sources": imported_sources, "imported_jobs": imported_jobs})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
