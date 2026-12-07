from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:20]}"


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("usr"))
    username: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RawMessage(Base):
    __tablename__ = "raw_messages"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("msg"))
    external_message_id: Mapped[str | None] = mapped_column(String(200), unique=True, nullable=True, index=True)
    sender_id: Mapped[str] = mapped_column(String(100), default="")
    content: Mapped[str] = mapped_column(Text)
    input_type: Mapped[str] = mapped_column(String(30), default="idea")
    source_platform: Mapped[str] = mapped_column(String(80), default="feishu")
    processing_status: Mapped[str] = mapped_column(String(30), default="captured", index=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Source(Base):
    __tablename__ = "sources"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("src"))
    canonical_key: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(500), default="")
    source_type: Mapped[str] = mapped_column(String(30), default="idea", index=True)
    url: Mapped[str] = mapped_column(Text, default="")
    platform: Mapped[str] = mapped_column(String(80), default="")
    author: Mapped[str] = mapped_column(String(200), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    transcript_text: Mapped[str] = mapped_column(Text, default="")
    raw_content_text: Mapped[str] = mapped_column(Text, default="")
    processing_status: Mapped[str] = mapped_column(String(30), default="captured", index=True)
    processing_stage: Mapped[str] = mapped_column(String(80), default="")
    progress: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str] = mapped_column(Text, default="")
    media_cache_path: Mapped[str] = mapped_column(Text, default="")
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    messages: Mapped[list[RawMessage]] = relationship(secondary="source_messages", lazy="selectin")
    notes: Mapped[list[AiNote]] = relationship(back_populates="source", cascade="all, delete-orphan")
    sections: Mapped[list[SourceSection]] = relationship(back_populates="source", cascade="all, delete-orphan", lazy="select")


class SourceMessage(Base):
    __tablename__ = "source_messages"
    raw_message_id: Mapped[str] = mapped_column(ForeignKey("raw_messages.id", ondelete="CASCADE"), primary_key=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"), primary_key=True)


class Domain(Base):
    __tablename__ = "domains"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("dom"))
    name: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Topic(Base):
    __tablename__ = "topics"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("top"))
    domain_id: Mapped[str | None] = mapped_column(ForeignKey("domains.id", ondelete="SET NULL"), nullable=True, index=True)
    parent_id: Mapped[str | None] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(300), index=True)
    node_type: Mapped[str] = mapped_column(String(30), default="topic")
    description: Mapped[str] = mapped_column(Text, default="")
    scope: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="active", index=True)
    canonical_topic_id: Mapped[str | None] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL"), nullable=True)
    created_from: Mapped[str] = mapped_column(String(30), default="manual")
    archived_reason: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    domain: Mapped[Domain | None] = relationship(lazy="selectin")
    parent: Mapped[Topic | None] = relationship(
        remote_side="Topic.id",
        foreign_keys=[parent_id],
        back_populates="children",
        lazy="selectin",
    )
    children: Mapped[list[Topic]] = relationship(
        back_populates="parent",
        foreign_keys=[parent_id],
        lazy="selectin",
    )
    note_links: Mapped[list[NoteTopic]] = relationship(back_populates="topic", cascade="all, delete-orphan", lazy="selectin")


class SourceSection(Base):
    __tablename__ = "source_sections"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("section"))
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"), index=True)
    ordinal: Mapped[int] = mapped_column(Integer, default=0)
    title: Mapped[str] = mapped_column(String(500), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    start_offset: Mapped[int] = mapped_column(Integer, default=0)
    end_offset: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    source: Mapped[Source] = relationship(back_populates="sections")


class AiNote(Base):
    __tablename__ = "ai_notes"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("note"))
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(500), default="")
    content: Mapped[str] = mapped_column(Text, default="")
    original_excerpt: Mapped[str] = mapped_column(Text, default="")
    source_location: Mapped[str] = mapped_column(String(300), default="")
    content_form: Mapped[str] = mapped_column(String(30), default="conclusion")
    origin_type: Mapped[str] = mapped_column(String(30), default="ai_summary")
    answer_basis: Mapped[str] = mapped_column(String(30), default="归纳")
    confidence: Mapped[str] = mapped_column(String(20), default="medium")
    review_status: Mapped[str] = mapped_column(String(30), default="pending", index=True)
    topic_status: Mapped[str] = mapped_column(String(30), default="unassigned", index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    ai_original_json: Mapped[str] = mapped_column(Text, default="")
    deepening_text: Mapped[str] = mapped_column(Text, default="")
    section_id: Mapped[str | None] = mapped_column(ForeignKey("source_sections.id", ondelete="SET NULL"), nullable=True, index=True)
    anchor_quote: Mapped[str] = mapped_column(Text, default="")
    anchor_prefix: Mapped[str] = mapped_column(Text, default="")
    anchor_suffix: Mapped[str] = mapped_column(Text, default="")
    anchor_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    anchor_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    source: Mapped[Source] = relationship(back_populates="notes", lazy="selectin")
    topic_links: Mapped[list[NoteTopic]] = relationship(back_populates="note", cascade="all, delete-orphan", lazy="selectin")


class LearningFeedback(Base):
    __tablename__ = "learning_feedback"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("feedback"))
    note_id: Mapped[str | None] = mapped_column(ForeignKey("ai_notes.id", ondelete="SET NULL"), nullable=True, index=True)
    source_id: Mapped[str | None] = mapped_column(ForeignKey("sources.id", ondelete="SET NULL"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(30), default="rejected", index=True)
    reason: Mapped[str] = mapped_column(Text, default="")
    note_title: Mapped[str] = mapped_column(String(500), default="")
    note_content: Mapped[str] = mapped_column(Text, default="")
    content_form: Mapped[str] = mapped_column(String(30), default="conclusion")
    origin_type: Mapped[str] = mapped_column(String(30), default="ai_summary")
    source_type: Mapped[str] = mapped_column(String(30), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class LearningProfile(Base):
    __tablename__ = "learning_profiles"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("profile"))
    version: Mapped[int] = mapped_column(Integer, default=1, unique=True, index=True)
    content: Mapped[str] = mapped_column(Text, default="")
    feedback_count: Mapped[int] = mapped_column(Integer, default=0)
    model_name: Mapped[str] = mapped_column(String(100), default="opencode-go")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class NoteTopic(Base):
    __tablename__ = "note_topics"
    __table_args__ = (UniqueConstraint("note_id", "topic_id", name="uq_note_topic"),)
    note_id: Mapped[str] = mapped_column(ForeignKey("ai_notes.id", ondelete="CASCADE"), primary_key=True)
    topic_id: Mapped[str] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"), primary_key=True)
    relation_type: Mapped[str] = mapped_column(String(20), default="related")

    note: Mapped[AiNote] = relationship(back_populates="topic_links")
    topic: Mapped[Topic] = relationship(back_populates="note_links", lazy="selectin")


class TopicProposal(Base):
    __tablename__ = "topic_proposals"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("proposal"))
    proposed_name: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    proposal_type: Mapped[str] = mapped_column(String(30), default="new")
    suggested_parent_id: Mapped[str | None] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL"), nullable=True)
    candidate_topic_id: Mapped[str | None] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL"), nullable=True)
    related_note_ids_json: Mapped[str] = mapped_column(Text, default="[]")
    reason: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="pending", index=True)
    result_topic_id: Mapped[str | None] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("job"))
    job_type: Mapped[str] = mapped_column(String(50), index=True)
    status: Mapped[str] = mapped_column(String(30), default="pending", index=True)
    source_id: Mapped[str | None] = mapped_column(ForeignKey("sources.id", ondelete="SET NULL"), nullable=True)
    input_json: Mapped[str] = mapped_column(Text, default="{}")
    result_json: Mapped[str] = mapped_column(Text, default="{}")
    priority: Mapped[str] = mapped_column(String(10), default="P1")
    progress: Mapped[int] = mapped_column(Integer, default=0)
    stage: Mapped[str] = mapped_column(String(80), default="queued")
    claimed_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    claim_token: Mapped[str | None] = mapped_column(String(100), nullable=True)
    claim_count: Mapped[int] = mapped_column(Integer, default=0)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    checkpoint_json: Mapped[str] = mapped_column(Text, default="{}")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    max_retry: Mapped[int] = mapped_column(Integer, default=3)
    error_message: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Device(Base):
    __tablename__ = "devices"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("device"))
    name: Mapped[str] = mapped_column(String(200), default="")
    token_hash: Mapped[str] = mapped_column(String(255), default="")
    status: Mapped[str] = mapped_column(String(30), default="offline")
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Evidence(Base):
    __tablename__ = "evidence"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("evd"))
    source_id: Mapped[str | None] = mapped_column(ForeignKey("sources.id", ondelete="SET NULL"), nullable=True)
    topic_id: Mapped[str | None] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL"), nullable=True)
    note_id: Mapped[str | None] = mapped_column(ForeignKey("ai_notes.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(500), default="")
    content: Mapped[str] = mapped_column(Text, default="")
    stance: Mapped[str] = mapped_column(String(30), default="supports")
    verification_status: Mapped[str] = mapped_column(String(30), default="pending")
    confidence: Mapped[str] = mapped_column(String(20), default="medium")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Draft(Base):
    __tablename__ = "drafts"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("draft"))
    title: Mapped[str] = mapped_column(String(500), default="")
    content_type: Mapped[str] = mapped_column(String(30), default="article")
    status: Mapped[str] = mapped_column(String(30), default="idea")
    topic_id: Mapped[str | None] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL"), nullable=True)
    outline: Mapped[str] = mapped_column(Text, default="")
    content: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class GrillingSession(Base):
    __tablename__ = "grilling_sessions"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("grill"))
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"), index=True)
    note_id: Mapped[str | None] = mapped_column(ForeignKey("ai_notes.id", ondelete="SET NULL"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(30), default="active")
    current_round: Mapped[int] = mapped_column(Integer, default=0)
    max_rounds: Mapped[int] = mapped_column(Integer, default=0)
    transcript_json: Mapped[str] = mapped_column(Text, default="[]")
    summary: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("audit"))
    actor: Mapped[str] = mapped_column(String(100), default="system")
    action: Mapped[str] = mapped_column(String(100), index=True)
    object_type: Mapped[str] = mapped_column(String(80), index=True)
    object_id: Mapped[str] = mapped_column(String(100), index=True)
    before_json: Mapped[str] = mapped_column(Text, default="{}")
    after_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
