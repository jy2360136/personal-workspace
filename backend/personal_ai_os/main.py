from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlparse, urlunparse

from dotenv import load_dotenv
from fastapi import Body, Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, selectinload

from .config import ROOT, get_settings
from .db import get_db, init_db
from .models import (
    AiNote,
    AuditLog,
    Device,
    Domain,
    Evidence,
    GrillingSession,
    Job,
    LearningFeedback,
    LearningProfile,
    NoteTopic,
    RawMessage,
    Source,
    SourceMessage,
    SourceSection,
    Topic,
    TopicProposal,
    User,
    utcnow,
)
from .security import COOKIE_NAME, create_access_token, current_user, ensure_admin, verify_password

load_dotenv(ROOT / ".env")
settings = get_settings()
app = FastAPI(title="Personal AI OS API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[item.strip() for item in settings.allowed_origins.split(",") if item.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

URL_RE = re.compile(r"https?://[^\s<>()\[\]{}]+", re.IGNORECASE)


def build_deepening_adapter():
    from phase0_agent.adapter import build_model_adapter

    return build_model_adapter("opencode-go")


@app.on_event("startup")
def startup() -> None:
    init_db()
    from .db import SessionLocal

    with SessionLocal() as db:
        ensure_admin(db)


class LoginIn(BaseModel):
    username: str
    password: str


class QuickInputIn(BaseModel):
    content: str = Field(min_length=1, max_length=100000)
    input_type: str = "auto"
    source_platform: str = "web"
    external_message_id: str | None = None
    sender_id: str = ""


class NotePatchIn(BaseModel):
    title: str | None = None
    content: str | None = None
    original_excerpt: str | None = None
    source_location: str | None = None
    content_form: str | None = None
    origin_type: str | None = None
    answer_basis: str | None = None


class BulkActionIn(BaseModel):
    note_ids: list[str]
    action: str
    reason: str = Field(default="", max_length=4000)


class RejectNoteIn(BaseModel):
    reason: str = Field(default="", max_length=4000)


class ProcessSourceIn(BaseModel):
    replace_pending: bool = False


class LearningProfileRebuildIn(BaseModel):
    limit: int = Field(default=100, ge=1, le=1000)


class LinkTopicIn(BaseModel):
    topic_id: str
    relation_type: str = "primary"


class ProposalIn(BaseModel):
    note_ids: list[str] = Field(min_length=1)
    proposed_name: str
    proposal_type: str = "new"
    suggested_parent_id: str | None = None
    candidate_topic_id: str | None = None
    description: str = ""
    reason: str = ""


class TopicCreateIn(BaseModel):
    name: str
    domain_id: str | None = None
    parent_id: str | None = None
    description: str = ""
    scope: str = ""


class ResearchIn(BaseModel):
    question: str = Field(min_length=1)
    scope: str = "note"


class TopicResearchIn(BaseModel):
    question: str = Field(min_length=1)
    scope: str = "topic"


class AgentCompleteIn(BaseModel):
    notes: list[dict[str, Any]] = Field(default_factory=list)
    sections: list[dict[str, Any]] = Field(default_factory=list)
    summary: str = ""
    source_title: str = ""
    transcript_text: str = ""


class DeviceRegisterIn(BaseModel):
    device_id: str = Field(min_length=3, max_length=64)
    name: str = ""
    capabilities: list[str] = Field(default_factory=list)
    agent_version: str = ""


class DeviceHeartbeatIn(BaseModel):
    device_id: str = Field(min_length=3, max_length=64)
    current_job_id: str = ""
    status: str = "online"


class AgentHeartbeatIn(BaseModel):
    stage: str = ""
    progress: int | None = Field(default=None, ge=0, le=100)
    checkpoint: dict[str, Any] | None = None
    extend_seconds: int = Field(default=120, ge=30, le=900)


class AgentFailIn(BaseModel):
    error_message: str = Field(min_length=1, max_length=20000)
    retryable: bool = True


def iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def audit(db: Session, *, action: str, object_type: str, object_id: str, before: Any = None, after: Any = None, actor: str = "user") -> None:
    db.add(AuditLog(action=action, object_type=object_type, object_id=object_id, actor=actor, before_json=json.dumps(before or {}, ensure_ascii=False, default=str), after_json=json.dumps(after or {}, ensure_ascii=False, default=str)))


def learning_feedback_dict(item: LearningFeedback) -> dict[str, Any]:
    return {
        "id": item.id,
        "note_id": item.note_id,
        "source_id": item.source_id,
        "action": item.action,
        "reason": item.reason,
        "note_title": item.note_title,
        "note_content": item.note_content,
        "content_form": item.content_form,
        "origin_type": item.origin_type,
        "source_type": item.source_type,
        "created_at": iso(item.created_at),
    }


def learning_profile_dict(item: LearningProfile) -> dict[str, Any]:
    return {
        "id": item.id,
        "version": item.version,
        "content": item.content,
        "feedback_count": item.feedback_count,
        "model_name": item.model_name,
        "created_at": iso(item.created_at),
    }


def record_learning_feedback(db: Session, note: AiNote, *, action: str, reason: str = "") -> LearningFeedback:
    source = db.get(Source, note.source_id)
    item = LearningFeedback(
        note_id=note.id,
        source_id=note.source_id,
        action=action,
        reason=reason.strip()[:4000],
        note_title=note.title,
        note_content=note.content,
        content_form=note.content_form,
        origin_type=note.origin_type,
        source_type=source.source_type if source else "",
    )
    db.add(item)
    return item


def resolve_source_sections(text: str, raw_sections: list[dict[str, Any]], *, fallback_title: str, fallback_summary: str) -> list[dict[str, Any]]:
    if not text.strip():
        return []
    resolved: list[dict[str, Any]] = []
    cursor = 0
    for item in raw_sections:
        if not isinstance(item, dict):
            continue
        end_quote = str(item.get("end_quote") or "").strip()
        title = str(item.get("title") or "").strip()
        summary = str(item.get("summary") or "").strip()
        if not end_quote or not title:
            continue
        position = text.find(end_quote, cursor)
        if position < 0:
            continue
        end = position + len(end_quote)
        if end <= cursor:
            continue
        resolved.append({"ordinal": len(resolved), "title": title[:500], "summary": summary, "start_offset": cursor, "end_offset": end})
        cursor = end
    if resolved and cursor < len(text):
        resolved[-1]["end_offset"] = len(text)
    if not resolved:
        resolved.append({"ordinal": 0, "title": fallback_title or "全文", "summary": fallback_summary, "start_offset": 0, "end_offset": len(text)})
    return resolved


def resolve_note_anchor(text: str, quote: str, sections: list[SourceSection]) -> dict[str, Any]:
    exact = str(quote or "").strip()
    if not exact:
        return {}
    first = text.find(exact)
    if first < 0 or text.find(exact, first + 1) >= 0:
        return {}
    end = first + len(exact)
    section = next((item for item in sections if item.start_offset <= first < item.end_offset), None)
    return {
        "section_id": section.id if section else None,
        "anchor_quote": exact,
        "anchor_prefix": text[max(0, first - 40):first],
        "anchor_suffix": text[end:min(len(text), end + 40)],
        "anchor_start": first,
        "anchor_end": end,
    }


def note_dict(note: AiNote) -> dict[str, Any]:
    topics = []
    primary_topic_id = None
    for link in note.topic_links:
        topics.append({"id": link.topic_id, "name": link.topic.name if link.topic else "", "relation_type": link.relation_type})
        if link.relation_type == "primary":
            primary_topic_id = link.topic_id
    return {
        "id": note.id,
        "source_id": note.source_id,
        "title": note.title,
        "content": note.content,
        "original_excerpt": note.original_excerpt,
        "source_location": note.source_location,
        "content_form": note.content_form,
        "origin_type": note.origin_type,
        "answer_basis": note.answer_basis,
        "confidence": note.confidence,
        "deepening_text": note.deepening_text,
        "section_id": note.section_id,
        "anchor_quote": note.anchor_quote,
        "anchor_prefix": note.anchor_prefix,
        "anchor_suffix": note.anchor_suffix,
        "anchor_start": note.anchor_start,
        "anchor_end": note.anchor_end,
        "review_status": note.review_status,
        "topic_status": note.topic_status,
        "primary_topic_id": primary_topic_id,
        "topics": topics,
        "version": note.version,
        "created_at": iso(note.created_at),
        "updated_at": iso(note.updated_at),
    }


def source_dict(source: Source, *, include_notes: bool = True) -> dict[str, Any]:
    notes = list(source.notes)
    counts = {
        "total": len(notes),
        "pending": sum(1 for note in notes if note.review_status == "pending"),
        "accepted": sum(1 for note in notes if note.review_status == "accepted"),
        "rejected": sum(1 for note in notes if note.review_status == "rejected"),
        "discarded": sum(1 for note in notes if note.review_status == "rejected"),
        "classified": sum(1 for note in notes if note.review_status == "accepted" and note.topic_status == "linked"),
        "unassigned": sum(1 for note in notes if note.review_status == "accepted" and note.topic_status == "unassigned"),
    }
    processed = counts["accepted"] + counts["rejected"]
    if source.archived_at is not None or (notes and all(note.review_status == "rejected" for note in notes)):
        user_state = "discarded"
    elif counts["pending"] > 0 or source.processing_status in {"queued", "processing", "failed"}:
        user_state = "pending"
    elif not notes and source.processing_status not in {"completed", "ready", "pending_review"}:
        user_state = "pending"
    else:
        user_state = "processed"
    result = {
        "id": source.id,
        "title": source.title,
        "source_type": source.source_type,
        "url": source.url,
        "platform": source.platform,
        "author": source.author,
        "summary": source.summary,
        "transcript_text": source.transcript_text,
        "processing_status": source.processing_status,
        "processing_stage": source.processing_stage,
        "user_state": user_state,
        "progress": source.progress,
        "error_message": source.error_message,
        "counts": counts,
        "processed": processed,
        "created_at": iso(source.created_at),
        "updated_at": iso(source.updated_at),
        "messages": [{"id": item.id, "content": item.content, "input_type": item.input_type, "received_at": iso(item.received_at)} for item in source.messages],
    }
    if include_notes:
        result["notes"] = [note_dict(note) for note in sorted(notes, key=lambda item: item.created_at, reverse=True)]
        result["sections"] = [
            {
                "id": section.id,
                "ordinal": section.ordinal,
                "title": section.title,
                "summary": section.summary,
                "start_offset": section.start_offset,
                "end_offset": section.end_offset,
            }
            for section in sorted(source.sections, key=lambda item: item.ordinal)
        ]
    return result


def topic_dict(topic: Topic, *, include_children: bool = True) -> dict[str, Any]:
    note_count = sum(1 for link in topic.note_links) if hasattr(topic, "note_links") else 0
    result = {
        "id": topic.id,
        "domain_id": topic.domain_id,
        "domain_name": topic.domain.name if topic.domain else "",
        "parent_id": topic.parent_id,
        "name": topic.name,
        "node_type": topic.node_type,
        "description": topic.description,
        "scope": topic.scope,
        "status": topic.status,
        "created_from": topic.created_from,
        "note_count": note_count,
        "created_at": iso(topic.created_at),
        "updated_at": iso(topic.updated_at),
    }
    if include_children:
        result["children"] = [topic_dict(child, include_children=False) for child in sorted(topic.children, key=lambda item: item.name)]
    return result


def normalize_url(url: str) -> str:
    parsed = urlparse(url.strip())
    return urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), parsed.path.rstrip("/") or "/", "", "", ""))


def classify_input(content: str, explicit: str = "auto") -> tuple[str, str, str]:
    urls = URL_RE.findall(content)
    url = urls[0] if urls else ""
    if explicit != "auto":
        source_type = explicit
    elif "bilibili.com" in url or "b23.tv" in url:
        source_type = "video"
    elif "youtube.com" in url or "youtu.be" in url:
        source_type = "video"
    elif "mp.weixin.qq.com" in url:
        source_type = "article"
    elif url:
        source_type = "article"
    else:
        source_type = "idea"
    platform = "Bilibili" if "bilibili.com" in url or "b23.tv" in url else "YouTube" if "youtube.com" in url or "youtu.be" in url else "微信公众号" if "mp.weixin.qq.com" in url else "飞书" if not url else urlparse(url).hostname or ""
    return source_type, platform, url


def canonical_key(source_type: str, content: str, url: str) -> str:
    if url:
        return f"{source_type}:{normalize_url(url)}"
    return f"idea:{hashlib.sha256(content.strip().encode('utf-8')).hexdigest()}"


def initial_source_title(source_type: str, platform: str, content: str) -> str:
    if source_type == "idea":
        return content[:100]
    match = re.search(r"[【\[]([^】\]]+)[】\]]", content)
    if match:
        title = re.sub(r"^[【\[]+|[】\]]+$", "", match.group(1)).strip()
        title = re.sub(r"\s*[-—]\s*(哔哩哔哩|bilibili).*$", "", title, flags=re.IGNORECASE).strip()
        if title:
            return title[:500]
    return f"{platform} 待解析"


@app.get("/api/health")
def health(db: Session = Depends(get_db)) -> dict[str, Any]:
    db.execute(select(1))
    return {"status": "ok", "database": "ok", "time": datetime.now(timezone.utc).isoformat()}


@app.post("/api/auth/login")
def login(payload: LoginIn, response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    user = db.scalar(select(User).where(User.username == payload.username))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    token = create_access_token(user)
    response.set_cookie(
        COOKIE_NAME,
        token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.access_token_minutes * 60,
        path="/",
    )
    return {"ok": True, "user": {"id": user.id, "username": user.username}}


@app.post("/api/auth/logout")
def logout(response: Response) -> dict[str, bool]:
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}


@app.get("/api/auth/me")
def me(user: User = Depends(current_user)) -> dict[str, Any]:
    return {"id": user.id, "username": user.username}


@app.get("/api/dashboard")
def dashboard(db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict[str, Any]:
    del user
    sources = db.scalars(select(Source).options(selectinload(Source.notes), selectinload(Source.messages))).all()
    all_notes = [note for source in sources for note in source.notes]
    return {
        "sources": len(sources),
        "notes": len(all_notes),
        "pending": sum(1 for note in all_notes if note.review_status == "pending"),
        "accepted": sum(1 for note in all_notes if note.review_status == "accepted"),
        "rejected": sum(1 for note in all_notes if note.review_status == "rejected"),
        "unassigned": sum(1 for note in all_notes if note.review_status == "accepted" and note.topic_status == "unassigned"),
        "topics": db.scalar(select(func.count()).select_from(Topic)) or 0,
        "jobs_pending": db.scalar(select(func.count()).select_from(Job).where(Job.status.in_(["pending", "retry_pending"]))) or 0,
    }


@app.post("/api/quick-input")
def quick_input(payload: QuickInputIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict[str, Any]:
    del user
    content = payload.content.strip()
    source_type, platform, url = classify_input(content, payload.input_type)
    key = canonical_key(source_type, content, url)
    source = db.scalar(select(Source).where(Source.canonical_key == key))
    if payload.external_message_id:
        existing_message = db.scalar(select(RawMessage).where(RawMessage.external_message_id == payload.external_message_id))
        if existing_message:
            existing_link = db.scalar(select(SourceMessage).where(SourceMessage.raw_message_id == existing_message.id))
            return {"ok": True, "duplicate": True, "source_id": existing_link.source_id if existing_link else None, "message_id": existing_message.id, "source_type": source_type}
    now = utcnow()
    message = RawMessage(
        external_message_id=payload.external_message_id,
        sender_id=payload.sender_id,
        content=content,
        input_type=source_type,
        source_platform=payload.source_platform,
        processing_status="queued",
    )
    db.add(message)
    db.flush()
    if not source:
        title = initial_source_title(source_type, platform, content)
        source = Source(
            canonical_key=key,
            title=title,
            source_type=source_type,
            url=url,
            platform=platform,
            raw_content_text=content if source_type == "idea" else "",
            processing_status="queued",
            processing_stage="queued",
        )
        db.add(source)
        db.flush()
    db.add(SourceMessage(raw_message_id=message.id, source_id=source.id))
    job_type = "parse_video" if source_type == "video" else "parse_article" if source_type == "article" else "parse_idea"
    existing_job = db.scalar(select(Job).where(Job.source_id == source.id, Job.job_type == job_type, Job.status.in_(["pending", "claimed", "processing", "retry_pending"])))
    if not existing_job and source.processing_status not in {"completed", "ready"}:
        db.add(Job(job_type=job_type, status="pending", source_id=source.id, input_json=json.dumps({"source_id": source.id, "url": source.url, "content": content}, ensure_ascii=False), priority="P1"))
    audit(db, action="quick_input", object_type="source", object_id=source.id, after={"message_id": message.id, "source_type": source_type})
    db.commit()
    return {"ok": True, "source_id": source.id, "message_id": message.id, "source_type": source_type}


@app.get("/api/inbox/sources")
def list_sources(
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
    q: str = Query(default=""),
    status: str = Query(default="all"),
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    del user
    query = select(Source).options(selectinload(Source.notes), selectinload(Source.messages)).order_by(Source.updated_at.desc()).limit(limit)
    if q:
        like = f"%{q}%"
        query = query.where((Source.title.ilike(like)) | (Source.summary.ilike(like)) | (Source.url.ilike(like)))
    sources = list(db.scalars(query).all())
    items = [source_dict(source, include_notes=False) for source in sources]
    if status == "pending":
        items = [item for item in items if item["counts"]["pending"] > 0 or item["processing_status"] in {"queued", "processing", "failed"}]
    elif status == "accepted":
        items = [item for item in items if item["counts"]["accepted"] > 0]
    elif status == "unassigned":
        items = [item for item in items if item["counts"]["unassigned"] > 0]
    totals = {
        "sources": len(items),
        "notes": sum(item["counts"]["total"] for item in items),
        "pending": sum(item["counts"]["pending"] for item in items),
        "accepted": sum(item["counts"]["accepted"] for item in items),
        "rejected": sum(item["counts"]["rejected"] for item in items),
    }
    return {"items": items, "totals": totals}


@app.get("/api/sources/{source_id}")
def get_source(source_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict[str, Any]:
    del user
    source = db.scalar(select(Source).where(Source.id == source_id).options(selectinload(Source.notes).selectinload(AiNote.topic_links).selectinload(NoteTopic.topic), selectinload(Source.messages)))
    if not source:
        raise HTTPException(status_code=404, detail="来源不存在")
    return source_dict(source)
@app.post("/api/sources/{source_id}/discard")
def discard_source(source_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict[str, Any]:
    del user
    source = db.get(Source, source_id)
    if not source:
        raise HTTPException(status_code=404, detail="来源不存在")
    idempotent = source.archived_at is not None
    if not idempotent:
        before = {"archived_at": iso(source.archived_at), "processing_status": source.processing_status}
        source.archived_at = utcnow()
        audit(db, action="discard_source", object_type="source", object_id=source.id, before=before, after={"archived_at": iso(source.archived_at)})
        db.commit()
    return {"ok": True, "source_id": source.id, "user_state": "discarded", "idempotent": idempotent}


@app.post("/api/sources/{source_id}/process")
def enqueue_source_processing(source_id: str, payload: ProcessSourceIn | None = Body(default=None), db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict[str, Any]:
    del user
    source = db.scalar(select(Source).where(Source.id == source_id).options(selectinload(Source.messages)))
    if not source:
        raise HTTPException(status_code=404, detail="来源不存在")
    if source.source_type not in {"video", "article", "idea"}:
        raise HTTPException(status_code=400, detail="不支持的来源类型")
    if source.source_type in {"video", "article"} and not source.url:
        raise HTTPException(status_code=400, detail="来源缺少可处理的 URL")
    job_type = f"parse_{source.source_type}"
    existing = db.scalar(select(Job).where(Job.source_id == source.id, Job.job_type == job_type, Job.status.in_(["pending", "claimed", "processing", "retry_pending"])))
    if existing:
        return {"ok": True, "job_id": existing.id, "status": existing.status, "reused": True}
    content = source.messages[-1].content if source.messages else source.raw_content_text or source.title
    replace_pending = bool(payload.replace_pending) if payload else False
    job = Job(
        job_type=job_type,
        status="pending",
        source_id=source.id,
        input_json=json.dumps({"source_id": source.id, "url": source.url, "content": content, "replace_pending": replace_pending}, ensure_ascii=False),
        priority="P1",
    )
    db.add(job)
    source.processing_status = "queued"
    source.processing_stage = "queued"
    source.error_message = ""
    db.flush()
    audit(db, action="enqueue_source_processing", object_type="source", object_id=source.id, after={"job_id": job.id, "job_type": job_type})
    db.commit()
    return {"ok": True, "job_id": job.id, "status": job.status, "reused": False}


@app.patch("/api/notes/{note_id}")
def patch_note(note_id: str, payload: NotePatchIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict[str, Any]:
    del user
    note = db.scalar(select(AiNote).where(AiNote.id == note_id).options(selectinload(AiNote.topic_links).selectinload(NoteTopic.topic)))
    if not note:
        raise HTTPException(status_code=404, detail="AI笔记不存在")
    before = note_dict(note)
    allowed = {"title", "content", "original_excerpt", "source_location", "content_form", "origin_type", "answer_basis"}
    for key, value in payload.model_dump(exclude_unset=True).items():
        if key in allowed and value is not None:
            setattr(note, key, value)
    note.version += 1
    if note.review_status == "accepted" and any(key in payload.model_fields_set for key in {"title", "content"}):
        note.review_status = "pending"
    audit(db, action="update_note", object_type="ai_note", object_id=note.id, before=before, after=note_dict(note))
    db.commit()
    db.refresh(note)
    return note_dict(note)


@app.post("/api/notes/{note_id}/accept")
def accept_note(note_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict[str, Any]:
    del user
    note = db.scalar(select(AiNote).where(AiNote.id == note_id).options(selectinload(AiNote.topic_links).selectinload(NoteTopic.topic)))
    if not note:
        raise HTTPException(status_code=404, detail="AI笔记不存在")
    before = note_dict(note)
    changed = note.review_status != "accepted"
    note.review_status = "accepted"
    if changed:
        record_learning_feedback(db, note, action="accepted")
    audit(db, action="accept_note", object_type="ai_note", object_id=note.id, before=before, after=note_dict(note))
    db.commit()
    return note_dict(note)


@app.post("/api/notes/{note_id}/reject")
def reject_note(note_id: str, payload: RejectNoteIn | None = Body(default=None), db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict[str, Any]:
    del user
    note = db.scalar(select(AiNote).where(AiNote.id == note_id).options(selectinload(AiNote.topic_links).selectinload(NoteTopic.topic)))
    if not note:
        raise HTTPException(status_code=404, detail="AI笔记不存在")
    before = note_dict(note)
    reason = (payload.reason if payload else "").strip()[:4000]
    changed = note.review_status != "rejected"
    note.review_status = "rejected"
    if changed or reason:
        latest = db.scalar(select(LearningFeedback).where(LearningFeedback.note_id == note.id, LearningFeedback.action == "rejected").order_by(LearningFeedback.created_at.desc()).limit(1))
        if latest is None or latest.reason != reason:
            record_learning_feedback(db, note, action="rejected", reason=reason)
    audit(db, action="reject_note", object_type="ai_note", object_id=note.id, before=before, after={**note_dict(note), "reason": reason})
    db.commit()
    return note_dict(note)


@app.post("/api/notes/{note_id}/restore")
def restore_note(note_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict[str, Any]:
    del user
    note = db.get(AiNote, note_id)
    if not note:
        raise HTTPException(status_code=404, detail="AI笔记不存在")
    note.review_status = "pending"
    audit(db, action="restore_note", object_type="ai_note", object_id=note.id)
    db.commit()
    return note_dict(note)


@app.post("/api/notes/bulk-action")
def bulk_note_action(payload: BulkActionIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict[str, Any]:
    del user
    if payload.action not in {"accept", "reject"}:
        raise HTTPException(status_code=400, detail="不支持的操作")
    notes = db.scalars(select(AiNote).where(AiNote.id.in_(payload.note_ids))).all()
    for note in notes:
        next_status = "accepted" if payload.action == "accept" else "rejected"
        changed = note.review_status != next_status
        note.review_status = next_status
        if changed:
            record_learning_feedback(db, note, action=next_status, reason=payload.reason)
        audit(db, action=f"bulk_{payload.action}", object_type="ai_note", object_id=note.id)
    db.commit()
    return {"ok": True, "updated": len(notes)}


@app.get("/api/learning/feedback")
def list_learning_feedback(
    action: str = Query(default="rejected"),
    limit: int = Query(default=100, ge=1, le=1000),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict[str, Any]:
    del user
    query = select(LearningFeedback).order_by(LearningFeedback.created_at.desc()).limit(limit)
    if action:
        query = query.where(LearningFeedback.action == action)
    items = list(db.scalars(query).all())
    return {"items": [learning_feedback_dict(item) for item in items], "total": len(items)}


@app.get("/api/learning/profile/latest")
def get_latest_learning_profile(db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict[str, Any]:
    del user
    profile = db.scalar(select(LearningProfile).order_by(LearningProfile.version.desc()).limit(1))
    return {"profile": learning_profile_dict(profile) if profile else None}


@app.post("/api/learning/profile/rebuild")
def rebuild_learning_profile(payload: LearningProfileRebuildIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict[str, Any]:
    del user
    rows = list(db.scalars(
        select(LearningFeedback)
        .where(LearningFeedback.action == "rejected", LearningFeedback.reason != "")
        .order_by(LearningFeedback.created_at.desc())
        .limit(payload.limit)
    ).all())
    if not rows:
        raise HTTPException(status_code=400, detail="还没有带原因的废弃反馈，无法重建学习画像")
    examples = "\n".join(
        f"- 类型：{item.source_type or '未知'}；笔记：{item.note_title}；废弃原因：{item.reason}"
        for item in rows
    )
    prompt = f"""请根据用户废弃 AI 笔记的记录，提炼一份简洁、可执行的中文学习偏好画像。
只输出 Markdown，不要输出代码块，不要复述敏感原文。
画像必须包含：
1. 用户真正想保留的知识类型；
2. 明确应避免的噪声（例如商业推广、空泛概括、重复拆条）；
3. 结论的聚合方式、证据要求、行动建议要求；
4. 问题生成的质量标准。
最多 12 条规则，避免从单条样本过度推断。

废弃记录：
{examples}
"""
    try:
        result = build_deepening_adapter().generate_text(prompt, instructions="你是个人学习偏好分析师，只输出 Markdown。", max_output_tokens=4096)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"学习画像生成不可用：{type(exc).__name__}") from exc
    content = str(getattr(result, "text", "") or "").strip()
    if not content:
        raise HTTPException(status_code=503, detail="学习画像生成返回空内容")
    version = int(db.scalar(select(func.max(LearningProfile.version))) or 0) + 1
    profile = LearningProfile(version=version, content=content, feedback_count=len(rows), model_name="opencode-go")
    db.add(profile)
    db.flush()
    audit(db, action="rebuild_learning_profile", object_type="learning_profile", object_id=profile.id, after={"version": version, "feedback_count": len(rows)})
    db.commit()
    return {"ok": True, "profile": learning_profile_dict(profile)}


@app.post("/api/notes/{note_id}/link-topic")
def link_note_topic(note_id: str, payload: LinkTopicIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict[str, Any]:
    del user
    note = db.scalar(select(AiNote).where(AiNote.id == note_id).options(selectinload(AiNote.topic_links).selectinload(NoteTopic.topic)))
    topic = db.get(Topic, payload.topic_id)
    if not note or not topic:
        raise HTTPException(status_code=404, detail="AI笔记或主题不存在")
    if payload.relation_type not in {"primary", "related"}:
        raise HTTPException(status_code=400, detail="关联类型不合法")
    if payload.relation_type == "primary":
        for link in note.topic_links:
            if link.relation_type == "primary":
                db.delete(link)
        note.review_status = "accepted"
        note.topic_status = "linked"
    existing = next((link for link in note.topic_links if link.topic_id == topic.id), None)
    if existing:
        existing.relation_type = payload.relation_type
    else:
        db.add(NoteTopic(note_id=note.id, topic_id=topic.id, relation_type=payload.relation_type))
    audit(db, action="link_note_topic", object_type="ai_note", object_id=note.id, after={"topic_id": topic.id, "relation_type": payload.relation_type})
    db.commit()
    db.expire_all()
    fresh = db.scalar(select(AiNote).where(AiNote.id == note.id).options(selectinload(AiNote.topic_links).selectinload(NoteTopic.topic)))
    return note_dict(fresh)


@app.get("/api/domains")
def list_domains(db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[dict[str, Any]]:
    del user
    domains = db.scalars(select(Domain).order_by(Domain.name)).all()
    return [{"id": item.id, "name": item.name, "description": item.description, "status": item.status} for item in domains]


@app.get("/api/topics/tree")
def topic_tree(db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[dict[str, Any]]:
    del user
    topics = db.scalars(select(Topic).options(selectinload(Topic.domain), selectinload(Topic.children)).order_by(Topic.name)).all()
    roots = [topic for topic in topics if not topic.parent_id]
    return [topic_dict(topic) for topic in roots]


@app.post("/api/topics")
def create_topic(payload: TopicCreateIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict[str, Any]:
    del user
    if payload.parent_id:
        parent = db.get(Topic, payload.parent_id)
        if not parent:
            raise HTTPException(status_code=404, detail="父主题不存在")
        if parent.parent_id:
            raise HTTPException(status_code=400, detail="第一版子主题下不允许继续嵌套")
    topic = Topic(name=payload.name.strip(), domain_id=payload.domain_id, parent_id=payload.parent_id, node_type="subtopic" if payload.parent_id else "topic", description=payload.description, scope=payload.scope, created_from="manual")
    db.add(topic)
    db.flush()
    audit(db, action="create_topic", object_type="topic", object_id=topic.id, after={"name": topic.name, "parent_id": topic.parent_id})
    db.commit()
    return topic_dict(topic, include_children=False)


@app.get("/api/topics/{topic_id}")
def get_topic(topic_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict[str, Any]:
    del user
    topic = db.scalar(select(Topic).where(Topic.id == topic_id).options(selectinload(Topic.domain), selectinload(Topic.children)))
    if not topic:
        raise HTTPException(status_code=404, detail="主题不存在")
    links = db.scalars(select(NoteTopic).where(NoteTopic.topic_id == topic.id).options(selectinload(NoteTopic.note).selectinload(AiNote.source), selectinload(NoteTopic.topic))).all()
    notes = [note_dict(link.note) for link in links if link.note.review_status == "accepted"]
    evidence = db.scalars(select(Evidence).where(Evidence.topic_id == topic.id)).all()
    result = topic_dict(topic)
    result["notes"] = notes
    result["evidence"] = [
        {"id": item.id, "title": item.title, "content": item.content, "stance": item.stance, "verification_status": item.verification_status, "confidence": item.confidence}
        for item in evidence
    ]
    return result
@app.post("/api/topics/{topic_id}/research")
def start_topic_research(topic_id: str, payload: TopicResearchIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict[str, Any]:
    del user
    topic = db.get(Topic, topic_id)
    if not topic:
        raise HTTPException(status_code=404, detail="主题不存在")
    linked_note = db.scalar(
        select(NoteTopic)
        .where(NoteTopic.topic_id == topic.id)
        .options(selectinload(NoteTopic.note))
    )
    job = Job(
        job_type="research",
        status="pending",
        source_id=linked_note.note.source_id if linked_note and linked_note.note else None,
        input_json=json.dumps({"topic_id": topic.id, "question": payload.question, "scope": payload.scope}, ensure_ascii=False),
        priority="P1",
    )
    db.add(job)
    db.flush()
    audit(db, action="start_topic_research", object_type="topic", object_id=topic.id, after={"job_id": job.id, "question": payload.question})
    db.commit()
    return {"ok": True, "job_id": job.id, "status": job.status, "topic_id": topic.id}


@app.post("/api/topic-proposals")
def create_topic_proposal(payload: ProposalIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict[str, Any]:
    del user
    notes = db.scalars(select(AiNote).where(AiNote.id.in_(payload.note_ids))).all()
    if len(notes) != len(set(payload.note_ids)):
        raise HTTPException(status_code=404, detail="部分AI笔记不存在")
    proposal = TopicProposal(
        proposed_name=payload.proposed_name.strip(),
        description=payload.description,
        proposal_type=payload.proposal_type,
        suggested_parent_id=payload.suggested_parent_id,
        candidate_topic_id=payload.candidate_topic_id,
        related_note_ids_json=json.dumps(payload.note_ids, ensure_ascii=False),
        reason=payload.reason,
    )
    db.add(proposal)
    db.flush()
    for note in notes:
        note.review_status = "accepted"
        note.topic_status = "proposed"
    audit(db, action="create_topic_proposal", object_type="topic_proposal", object_id=proposal.id, after={"name": proposal.proposed_name, "note_ids": payload.note_ids})
    db.commit()
    return {"id": proposal.id, "status": proposal.status, "proposed_name": proposal.proposed_name, "note_ids": payload.note_ids}


@app.get("/api/topic-proposals")
def list_topic_proposals(db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[dict[str, Any]]:
    del user
    rows = db.scalars(select(TopicProposal).order_by(TopicProposal.created_at.desc())).all()
    return [
        {
            "id": item.id,
            "proposed_name": item.proposed_name,
            "description": item.description,
            "proposal_type": item.proposal_type,
            "suggested_parent_id": item.suggested_parent_id,
            "candidate_topic_id": item.candidate_topic_id,
            "note_ids": json.loads(item.related_note_ids_json or "[]"),
            "reason": item.reason,
            "status": item.status,
            "created_at": iso(item.created_at),
        }
        for item in rows
    ]


@app.post("/api/topic-proposals/{proposal_id}/accept")
def accept_topic_proposal(proposal_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict[str, Any]:
    del user
    proposal = db.get(TopicProposal, proposal_id)
    if not proposal or proposal.status != "pending":
        raise HTTPException(status_code=404, detail="主题候选不存在或已处理")
    note_ids = json.loads(proposal.related_note_ids_json or "[]")
    if proposal.proposal_type == "existing" and proposal.candidate_topic_id:
        topic = db.get(Topic, proposal.candidate_topic_id)
    else:
        parent = db.get(Topic, proposal.suggested_parent_id) if proposal.suggested_parent_id else None
        topic = Topic(
            name=proposal.proposed_name,
            domain_id=parent.domain_id if parent else None,
            parent_id=parent.id if parent else None,
            node_type="subtopic" if parent else "topic",
            description=proposal.description,
            created_from="proposal",
        )
        db.add(topic)
        db.flush()
    if not topic:
        raise HTTPException(status_code=404, detail="目标主题不存在")
    for note in db.scalars(select(AiNote).where(AiNote.id.in_(note_ids))).all():
        existing = db.scalar(select(NoteTopic).where(NoteTopic.note_id == note.id, NoteTopic.topic_id == topic.id))
        if not existing:
            db.add(NoteTopic(note_id=note.id, topic_id=topic.id, relation_type="primary"))
        note.review_status = "accepted"
        note.topic_status = "linked"
    proposal.status = "accepted"
    proposal.result_topic_id = topic.id
    proposal.decided_at = utcnow()
    audit(db, action="accept_topic_proposal", object_type="topic_proposal", object_id=proposal.id, after={"topic_id": topic.id})
    db.commit()
    return {"ok": True, "topic": topic_dict(topic, include_children=False)}


@app.post("/api/notes/{note_id}/research")
def start_note_research(note_id: str, payload: ResearchIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict[str, Any]:
    del user
    note = db.get(AiNote, note_id)
    if not note:
        raise HTTPException(status_code=404, detail="AI笔记不存在")
    job = Job(
        job_type="research",
        status="pending",
        source_id=note.source_id,
        input_json=json.dumps({"note_id": note.id, "question": payload.question, "scope": payload.scope}, ensure_ascii=False),
        priority="P1",
    )
    db.add(job)
    db.flush()
    note.topic_status = "proposed"
    audit(db, action="start_research", object_type="ai_note", object_id=note.id, after={"job_id": job.id})
    db.commit()
    return {"ok": True, "job_id": job.id, "status": job.status}


@app.post("/api/ingest/feishu")
def ingest_feishu_message(payload: QuickInputIn, db: Session = Depends(get_db), x_agent_token: str | None = Header(default=None)) -> dict[str, Any]:
    if x_agent_token != settings.agent_api_token:
        raise HTTPException(status_code=401, detail="Agent Token 无效")
    content = payload.content.strip()
    source_type, platform, url = classify_input(content, payload.input_type)
    key = canonical_key(source_type, content, url)
    if payload.external_message_id:
        existing_message = db.scalar(select(RawMessage).where(RawMessage.external_message_id == payload.external_message_id))
        if existing_message:
            existing_link = db.scalar(select(SourceMessage).where(SourceMessage.raw_message_id == existing_message.id))
            return {"ok": True, "duplicate": True, "source_id": existing_link.source_id if existing_link else None, "message_id": existing_message.id, "source_type": source_type}
    source = db.scalar(select(Source).where(Source.canonical_key == key))
    message = RawMessage(external_message_id=payload.external_message_id, sender_id=payload.sender_id, content=content, input_type=source_type, source_platform=payload.source_platform, processing_status="queued")
    db.add(message)
    db.flush()
    if not source:
        source = Source(canonical_key=key, title=initial_source_title(source_type, platform, content), source_type=source_type, url=url, platform=platform, raw_content_text=content if source_type == "idea" else "", processing_status="queued", processing_stage="queued")
        db.add(source)
        db.flush()
    db.add(SourceMessage(raw_message_id=message.id, source_id=source.id))
    job_type = f"parse_{source_type}"
    existing_job = db.scalar(select(Job).where(Job.source_id == source.id, Job.job_type == job_type, Job.status.in_(["pending", "claimed", "processing", "retry_pending"])))
    if not existing_job and source.processing_status not in {"completed", "ready"}:
        db.add(Job(job_type=job_type, status="pending", source_id=source.id, input_json=json.dumps({"source_id": source.id, "url": source.url, "content": content}, ensure_ascii=False), priority="P1"))
    db.commit()
    return {"ok": True, "source_id": source.id, "message_id": message.id}


@app.post("/api/agent/devices/register")
def register_agent_device(payload: DeviceRegisterIn, db: Session = Depends(get_db), x_agent_token: str | None = Header(default=None)) -> dict[str, Any]:
    if x_agent_token != settings.agent_api_token:
        raise HTTPException(status_code=401, detail="Agent Token 无效")
    now = utcnow()
    device = db.get(Device, payload.device_id)
    if not device:
        device = Device(id=payload.device_id, name=payload.name, status="online", last_heartbeat_at=now)
        db.add(device)
    else:
        device.name = payload.name or device.name
        device.status = "online"
        device.last_heartbeat_at = now
    db.commit()
    return {"ok": True, "device_id": device.id, "status": device.status, "last_heartbeat_at": iso(device.last_heartbeat_at)}


@app.post("/api/agent/devices/heartbeat")
def heartbeat_agent_device(payload: DeviceHeartbeatIn, db: Session = Depends(get_db), x_agent_token: str | None = Header(default=None)) -> dict[str, Any]:
    if x_agent_token != settings.agent_api_token:
        raise HTTPException(status_code=401, detail="Agent Token 无效")
    device = db.get(Device, payload.device_id)
    if not device:
        device = Device(id=payload.device_id, name=payload.device_id, status=payload.status or "online", last_heartbeat_at=utcnow())
        db.add(device)
    else:
        device.status = payload.status or ("busy" if payload.current_job_id else "online")
        device.last_heartbeat_at = utcnow()
    db.commit()
    return {"ok": True, "device_id": device.id, "status": device.status, "current_job_id": payload.current_job_id}


@app.post("/api/agent/jobs/claim")
def claim_agent_job(db: Session = Depends(get_db), x_agent_token: str | None = Header(default=None), x_device_id: str | None = Header(default=None)) -> dict[str, Any]:
    if x_agent_token != settings.agent_api_token:
        raise HTTPException(status_code=401, detail="Agent Token 无效")
    now = utcnow()
    if x_device_id:
        device = db.get(Device, x_device_id)
        if not device:
            db.add(Device(id=x_device_id, name=x_device_id, status="busy", last_heartbeat_at=now))
        else:
            device.status = "busy"
            device.last_heartbeat_at = now
    claimable = or_(
        Job.status.in_(["pending", "retry_pending"]),
        and_(Job.status.in_(["claimed", "processing"]), Job.lease_expires_at.is_not(None), Job.lease_expires_at < now),
    )
    job = db.scalar(select(Job).where(claimable).order_by(Job.created_at).with_for_update(skip_locked=True))
    if not job:
        return {"claimed": False}
    token = uuid.uuid4().hex
    job.status = "claimed"
    job.claimed_by = x_device_id or "agent"
    job.claim_token = token
    job.claim_count += 1
    job.lease_expires_at = now + timedelta(seconds=120)
    job.last_heartbeat_at = now
    job.started_at = job.started_at or now
    job.stage = "claimed"
    job.error_message = ""
    db.commit()
    return {
        "claimed": True,
        "job_id": job.id,
        "job_type": job.job_type,
        "source_id": job.source_id,
        "input": json.loads(job.input_json or "{}"),
        "claim_token": token,
        "lease_expires_at": iso(job.lease_expires_at),
        "claim_count": job.claim_count,
    }


@app.post("/api/agent/jobs/{job_id}/heartbeat")
@app.post("/api/agent/jobs/{job_id}/checkpoint")
def heartbeat_agent_job(job_id: str, payload: AgentHeartbeatIn, db: Session = Depends(get_db), x_agent_token: str | None = Header(default=None), x_claim_token: str | None = Header(default=None)) -> dict[str, Any]:
    if x_agent_token != settings.agent_api_token:
        raise HTTPException(status_code=401, detail="Agent Token 无效")
    job = db.get(Job, job_id)
    if not job or job.claim_token != x_claim_token:
        raise HTTPException(status_code=409, detail="任务不存在或 Claim Token 不匹配")
    if job.status not in {"claimed", "processing"}:
        raise HTTPException(status_code=409, detail="任务当前状态不允许心跳")
    now = utcnow()
    job.status = "processing"
    job.lease_expires_at = now + timedelta(seconds=payload.extend_seconds)
    job.last_heartbeat_at = now
    if payload.stage:
        job.stage = payload.stage
    if payload.progress is not None:
        job.progress = payload.progress
    if payload.checkpoint is not None:
        job.checkpoint_json = json.dumps(payload.checkpoint, ensure_ascii=False)
    db.commit()
    return {"ok": True, "job_id": job.id, "status": job.status, "stage": job.stage, "progress": job.progress, "lease_expires_at": iso(job.lease_expires_at)}


@app.post("/api/agent/jobs/{job_id}/fail")
def fail_agent_job(job_id: str, payload: AgentFailIn, db: Session = Depends(get_db), x_agent_token: str | None = Header(default=None), x_claim_token: str | None = Header(default=None)) -> dict[str, Any]:
    if x_agent_token != settings.agent_api_token:
        raise HTTPException(status_code=401, detail="Agent Token 无效")
    job = db.get(Job, job_id)
    if not job or job.claim_token != x_claim_token:
        raise HTTPException(status_code=409, detail="任务不存在或 Claim Token 不匹配")
    if job.status not in {"claimed", "processing"}:
        raise HTTPException(status_code=409, detail="任务当前状态不允许失败回写")
    job.error_message = payload.error_message
    if payload.retryable and job.retry_count < job.max_retry:
        job.retry_count += 1
        job.status = "retry_pending"
        job.stage = "retry_pending"
        job.error_message = payload.error_message
    else:
        job.status = "failed"
        job.stage = "failed"
        job.completed_at = utcnow()
    job.claim_token = None
    job.lease_expires_at = None
    db.commit()
    return {"ok": True, "job_id": job.id, "status": job.status, "retry_count": job.retry_count}


@app.post("/api/agent/jobs/{job_id}/complete")
def complete_agent_job(job_id: str, payload: AgentCompleteIn, db: Session = Depends(get_db), x_agent_token: str | None = Header(default=None), x_claim_token: str | None = Header(default=None)) -> dict[str, Any]:
    if x_agent_token != settings.agent_api_token:
        raise HTTPException(status_code=401, detail="Agent Token 无效")
    job = db.get(Job, job_id)
    if not job or job.claim_token != x_claim_token:
        raise HTTPException(status_code=409, detail="任务不存在或 Claim Token 不匹配")
    if job.status == "completed":
        previous = json.loads(job.result_json or "{}")
        return {"ok": True, "idempotent": True, "note_ids": previous.get("note_ids", [])}
    if job.status not in {"claimed", "processing"}:
        raise HTTPException(status_code=409, detail="任务当前状态不允许完成回写")
    job_input = json.loads(job.input_json or "{}")
    source = db.get(Source, job.source_id) if job.source_id else None
    source_text = (payload.transcript_text or (source.transcript_text if source else "") or (source.raw_content_text if source else "")).strip()
    deleted_pending = []
    if bool(job_input.get("replace_pending")) and payload.notes and job.source_id:
        pending_notes = list(db.scalars(select(AiNote).where(AiNote.source_id == job.source_id, AiNote.review_status == "pending")).all())
        for old_note in pending_notes:
            deleted_pending.append(old_note.id)
            audit(db, action="replace_pending_note", object_type="ai_note", object_id=old_note.id, before=note_dict(old_note), after={"replaced_by_job": job.id})
            db.delete(old_note)
        db.flush()

    sections: list[SourceSection] = []
    if source and source.source_type in {"video", "article"} and source_text:
        for existing_note in db.scalars(select(AiNote).where(AiNote.source_id == source.id)).all():
            existing_note.section_id = None
        for old_section in db.scalars(select(SourceSection).where(SourceSection.source_id == source.id)).all():
            db.delete(old_section)
        db.flush()
        section_specs = resolve_source_sections(
            source_text,
            payload.sections,
            fallback_title=payload.source_title or source.title or "全文",
            fallback_summary=payload.summary or source.summary or "",
        )
        for spec in section_specs:
            section = SourceSection(
                source_id=source.id,
                ordinal=spec["ordinal"],
                title=spec["title"],
                summary=spec["summary"],
                start_offset=spec["start_offset"],
                end_offset=spec["end_offset"],
            )
            db.add(section)
            sections.append(section)
        db.flush()

    prepared_notes: list[dict[str, Any]] = []
    anchor_index: dict[tuple[int, int], int] = {}
    for item in payload.notes:
        if not isinstance(item, dict):
            continue
        prepared = dict(item)
        anchor = resolve_note_anchor(source_text, str(item.get("original_excerpt") or ""), sections) if source_text else {}
        anchor_key = (int(anchor["anchor_start"]), int(anchor["anchor_end"])) if anchor else None
        if anchor_key is not None and anchor_key in anchor_index:
            existing = prepared_notes[anchor_index[anchor_key]]
            extra = str(item.get("content") or "").strip()
            if extra and extra not in str(existing.get("content") or ""):
                existing["content"] = (str(existing.get("content") or "").rstrip() + "\n\n补充：\n" + extra).strip()
            continue
        if anchor_key is not None:
            anchor_index[anchor_key] = len(prepared_notes)
        prepared.update(anchor)
        prepared_notes.append(prepared)

    created = []
    for item in prepared_notes:
        if not job.source_id:
            continue
        note = AiNote(
            source_id=job.source_id,
            title=str(item.get("title") or "AI笔记")[:500],
            content=str(item.get("content") or ""),
            original_excerpt=str(item.get("original_excerpt") or ""),
            source_location=str(item.get("source_location") or ""),
            content_form=str(item.get("content_form") or "conclusion"),
            origin_type=str(item.get("origin_type") or "ai_summary"),
            answer_basis=str(item.get("answer_basis") or "归纳"),
            confidence=str(item.get("confidence") or "medium"),
            section_id=item.get("section_id"),
            anchor_quote=str(item.get("anchor_quote") or ""),
            anchor_prefix=str(item.get("anchor_prefix") or ""),
            anchor_suffix=str(item.get("anchor_suffix") or ""),
            anchor_start=item.get("anchor_start"),
            anchor_end=item.get("anchor_end"),
            ai_original_json=json.dumps(item, ensure_ascii=False),
        )
        db.add(note)
        db.flush()
        created.append(note.id)
    job.status = "completed"
    job.progress = 100
    job.stage = "completed"
    job.completed_at = utcnow()
    job.last_heartbeat_at = job.completed_at
    job.result_json = json.dumps({"summary": payload.summary, "note_ids": created, "deleted_pending_note_ids": deleted_pending, "section_count": len(sections)}, ensure_ascii=False)
    if job.source_id:
        source = db.get(Source, job.source_id)
        if source:
            source.processing_status = "pending_review" if created else "ready"
            source.progress = 100
            source.processing_stage = "pending_review"
            if payload.source_title:
                source.title = payload.source_title[:500]
            if payload.summary:
                source.summary = payload.summary
            if payload.transcript_text:
                source.transcript_text = payload.transcript_text
    db.commit()
    return {"ok": True, "note_ids": created, "deleted_pending_notes": len(deleted_pending), "section_count": len(sections)}
class GrillingStartIn(BaseModel):
    max_rounds: int = Field(default=0, ge=0)


class GrillingRoundIn(BaseModel):
    questions: list[dict[str, Any]]
    answers: list[str] = Field(default_factory=list)


class GrillingChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=20000)


class GrillingFinishIn(BaseModel):
    summary: str = ""
    notes: list[dict[str, Any]] = Field(default_factory=list)


@app.post("/api/sources/{source_id}/grilling/start")
def start_grilling(source_id: str, payload: GrillingStartIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict[str, Any]:
    del user
    source = db.get(Source, source_id)
    if not source:
        raise HTTPException(status_code=404, detail="来源不存在")
    session = GrillingSession(source_id=source.id, max_rounds=payload.max_rounds, transcript_json="[]")
    db.add(session)
    db.commit()
    return {"id": session.id, "source_id": source.id, "note_id": None, "status": session.status, "current_round": 0, "max_rounds": session.max_rounds}


@app.post("/api/notes/{note_id}/grilling/start")
def start_note_grilling(note_id: str, payload: GrillingStartIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict[str, Any]:
    del user
    note = db.get(AiNote, note_id)
    if not note:
        raise HTTPException(status_code=404, detail="AI笔记不存在")
    session = db.scalar(
        select(GrillingSession)
        .where(GrillingSession.note_id == note.id, GrillingSession.status == "active")
        .order_by(GrillingSession.created_at.desc())
    )
    if not session:
        session = GrillingSession(source_id=note.source_id, note_id=note.id, max_rounds=payload.max_rounds, transcript_json="[]")
        db.add(session)
        db.commit()
    return {
        "id": session.id,
        "source_id": session.source_id,
        "note_id": session.note_id,
        "status": session.status,
        "current_round": session.current_round,
        "max_rounds": session.max_rounds,
        "transcript": json.loads(session.transcript_json or "[]"),
    }


@app.get("/api/grilling/{session_id}")
def get_grilling(session_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict[str, Any]:
    del user
    session = db.get(GrillingSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="追问会话不存在")
    return {"id": session.id, "source_id": session.source_id, "note_id": session.note_id, "status": session.status, "current_round": session.current_round, "max_rounds": session.max_rounds, "transcript": json.loads(session.transcript_json or "[]"), "summary": session.summary}


@app.post("/api/grilling/{session_id}/chat")
def chat_grilling(session_id: str, payload: GrillingChatIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict[str, Any]:
    del user
    session = db.get(GrillingSession, session_id)
    if not session or session.status != "active":
        raise HTTPException(status_code=404, detail="追问会话不存在或已结束")
    note = db.get(AiNote, session.note_id) if session.note_id else None
    source = db.get(Source, session.source_id)
    transcript = json.loads(session.transcript_json or "[]")
    history_lines = []
    for item in transcript[-6:]:
        role = "用户" if item.get("role") == "user" else "助手"
        content = str(item.get("content") or "").strip()
        if content:
            history_lines.append(f"{role}：{content}")
    context_text = (source.transcript_text or source.raw_content_text or source.summary or "")[:12000] if source else ""
    prompt = f"""你正在帮助用户继续深入一条 AI 笔记，而不是泛泛聊天。

笔记标题：{note.title if note else "未命名"}
笔记内容：{note.content if note else ""}
原文摘录：{note.original_excerpt if note else ""}
来源摘要：{source.summary if source else ""}
来源文稿摘录：{context_text}

最近的对话：
{chr(10).join(history_lines) if history_lines else "暂无"}

用户刚刚说：{payload.message.strip()}

请用中文直接回应，并严格区分：
1. 对用户想法的直接回应；
2. 其中可能存在的假设、矛盾或证据缺口；
3. 3 个继续追问的问题；
4. 2 个可以继续深化的方向。
不要编造原文不存在的事实；不确定时明确说明。"""
    try:
        result = build_deepening_adapter().generate_text(
            prompt,
            instructions="你是严谨的中文学习研究助手，优先澄清问题和证据，不迎合用户，不把推断说成事实。",
            max_output_tokens=1800,
        )
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"本地模型调用失败：{type(exc).__name__}") from exc
    assistant_message = result.text.strip()
    if not assistant_message:
        raise HTTPException(status_code=502, detail="本地模型返回了空内容")
    transcript.append({"role": "user", "content": payload.message.strip()})
    transcript.append({"role": "assistant", "content": assistant_message})
    session.current_round += 1
    session.transcript_json = json.dumps(transcript, ensure_ascii=False)
    if note:
        exchange = f"用户：{payload.message.strip()}\nAI：{assistant_message}"
        note.deepening_text = f"{note.deepening_text.strip()}\n\n{exchange}".strip()
        note.version += 1
    audit(db, action="deepen_note", object_type="grilling_session", object_id=session.id, after={"note_id": session.note_id, "round": session.current_round})
    db.commit()
    return {
        "ok": True,
        "session_id": session.id,
        "assistant_message": assistant_message,
        "current_round": session.current_round,
        "transcript": transcript,
        "deepening_text": note.deepening_text if note else "",
    }


@app.post("/api/grilling/{session_id}/round")
def add_grilling_round(session_id: str, payload: GrillingRoundIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict[str, Any]:
    del user
    session = db.get(GrillingSession, session_id)
    if not session or session.status != "active":
        raise HTTPException(status_code=404, detail="追问会话不存在或已结束")
    if session.max_rounds > 0 and session.current_round >= session.max_rounds:
        raise HTTPException(status_code=400, detail="已达到最大追问轮数")
    transcript = json.loads(session.transcript_json or "[]")
    transcript.append({"round": session.current_round + 1, "questions": payload.questions, "answers": payload.answers})
    session.current_round += 1
    session.transcript_json = json.dumps(transcript, ensure_ascii=False)
    db.commit()
    return {"ok": True, "current_round": session.current_round, "transcript": transcript}


@app.post("/api/grilling/{session_id}/finish")
def finish_grilling(session_id: str, payload: GrillingFinishIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict[str, Any]:
    del user
    session = db.get(GrillingSession, session_id)
    if not session or session.status != "active":
        raise HTTPException(status_code=404, detail="追问会话不存在或已结束")
    created = []
    for item in payload.notes:
        note = AiNote(
            source_id=session.source_id,
            title=str(item.get("title") or "AI笔记")[:500],
            content=str(item.get("content") or ""),
            original_excerpt=str(item.get("original_excerpt") or ""),
            source_location=str(item.get("source_location") or "深度追问"),
            content_form=str(item.get("content_form") or "conclusion"),
            origin_type="deep_grilling",
            answer_basis=str(item.get("answer_basis") or "归纳"),
            confidence=str(item.get("confidence") or "medium"),
            ai_original_json=json.dumps(item, ensure_ascii=False),
        )
        db.add(note)
        db.flush()
        created.append(note.id)
    session.status = "completed"
    session.summary = payload.summary
    db.commit()
    return {"ok": True, "note_ids": created, "summary": payload.summary}
