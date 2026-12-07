from __future__ import annotations

import json
import os
import tempfile
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

TEST_DB = Path(tempfile.gettempdir()) / f"personal_ai_os_test_{uuid.uuid4().hex}.db"
os.environ["PERSONAL_AI_OS_DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["PERSONAL_AI_OS_SECRET_KEY"] = "test-secret-key-with-at-least-32-characters"
os.environ["PERSONAL_AI_OS_ADMIN_USERNAME"] = "admin"
os.environ["PERSONAL_AI_OS_ADMIN_PASSWORD"] = "test-password"
os.environ["PERSONAL_AI_OS_AGENT_API_TOKEN"] = "test-agent-token"
os.environ["PERSONAL_AI_OS_ENVIRONMENT"] = "test"

from personal_ai_os.db import Base, SessionLocal, engine  # noqa: E402
from personal_ai_os.main import app  # noqa: E402
from personal_ai_os import main as main_module  # noqa: E402
from personal_ai_os.models import AiNote, Device, Job, LearningFeedback, LearningProfile, RawMessage, Source, utcnow  # noqa: E402

AGENT_HEADERS = {"x-agent-token": "test-agent-token"}


@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as test_client:
        yield test_client
    Base.metadata.drop_all(bind=engine)


def login(client: TestClient) -> None:
    response = client.post("/api/auth/login", json={"username": "admin", "password": "test-password"})
    assert response.status_code == 200
    assert response.json()["user"]["username"] == "admin"


def test_health_and_cookie_auth(client: TestClient) -> None:
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/auth/me").status_code == 401
    assert client.post("/api/auth/login", json={"username": "admin", "password": "wrong"}).status_code == 401
    login(client)
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["username"] == "admin"


def test_quick_input_deduplicates_source_but_keeps_raw_messages(client: TestClient) -> None:
    login(client)
    payload = {"content": "【测试视频标题-哔哩哔哩】 https://www.bilibili.com/video/BV1test", "input_type": "auto"}
    first = client.post("/api/quick-input", json=payload)
    second = client.post("/api/quick-input", json=payload)
    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["source_id"] == second.json()["source_id"]
    assert first.json()["source_type"] == "video"

    with SessionLocal() as db:
        sources = db.scalars(select(Source)).all()
        messages = db.scalars(select(RawMessage)).all()
        assert len(sources) == 1
        assert len(messages) == 2

    detail = client.get(f"/api/sources/{first.json()['source_id']}")
    assert detail.status_code == 200
    assert len(detail.json()["messages"]) == 2


def test_source_process_endpoint_is_idempotent(client: TestClient) -> None:
    login(client)
    created = client.post("/api/quick-input", json={"content": "这是需要重新处理的随想"}).json()
    first = client.post(f"/api/sources/{created['source_id']}/process")
    second = client.post(f"/api/sources/{created['source_id']}/process")
    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["job_id"] == second.json()["job_id"]
    assert second.json()["reused"] is True


def test_source_discard_is_idempotent_and_soft_delete(client: TestClient) -> None:
    login(client)
    created = client.post("/api/quick-input", json={"content": "这是准备废弃的误提交内容"}).json()
    source_id = created["source_id"]
    message_id = created["message_id"]

    first = client.post(f"/api/sources/{source_id}/discard")
    second = client.post(f"/api/sources/{source_id}/discard")
    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["user_state"] == "discarded"
    assert second.json()["idempotent"] is True

    detail = client.get(f"/api/sources/{source_id}")
    assert detail.status_code == 200
    assert detail.json()["user_state"] == "discarded"

    with SessionLocal() as db:
        source = db.get(Source, source_id)
        message = db.get(RawMessage, message_id)
        assert source is not None
        assert source.archived_at is not None
        assert message is not None
        assert message.content == "这是准备废弃的误提交内容"


def test_agent_job_to_reviewed_topic_flow(client: TestClient) -> None:
    login(client)
    ingest = client.post(
        "/api/ingest/feishu",
        headers=AGENT_HEADERS,
        json={"content": "【完整链路视频-哔哩哔哩】 https://www.bilibili.com/video/BV1flow", "input_type": "auto"},
    )
    assert ingest.status_code == 200
    source_id = ingest.json()["source_id"]

    registered = client.post(
        "/api/agent/devices/register",
        headers=AGENT_HEADERS,
        json={"device_id": "test-device", "name": "pytest-home-pc", "capabilities": ["video", "asr"]},
    )
    assert registered.status_code == 200

    claimed = client.post("/api/agent/jobs/claim", headers={**AGENT_HEADERS, "x-device-id": "test-device"})
    assert claimed.status_code == 200
    claim = claimed.json()
    assert claim["claimed"] is True
    assert claim["job_type"] == "parse_video"

    heartbeat = client.post(
        f"/api/agent/jobs/{claim['job_id']}/heartbeat",
        headers={**AGENT_HEADERS, "x-claim-token": claim["claim_token"]},
        json={"stage": "video_probe", "progress": 15, "checkpoint": {"completed_stages": ["video_probe"]}, "extend_seconds": 120},
    )
    assert heartbeat.status_code == 200
    assert heartbeat.json()["stage"] == "video_probe"

    complete = client.post(
        f"/api/agent/jobs/{claim['job_id']}/complete",
        headers={**AGENT_HEADERS, "x-claim-token": claim["claim_token"]},
        json={
            "summary": "测试摘要",
            "source_title": "完整链路视频",
            "transcript_text": "这是回写字幕文本。",
            "sections": [{"title": "第一章", "summary": "章节摘要", "end_quote": "这是回写字幕文本。"}],
            "notes": [
                {
                    "title": "测试笔记",
                    "content": "这是一条待审核 AI 笔记",
                    "content_form": "conclusion",
                    "origin_type": "ai_summary",
                    "original_excerpt": "回写字幕",
                }
            ],
        },
    )
    assert complete.status_code == 200
    note_id = complete.json()["note_ids"][0]
    repeated = client.post(
        f"/api/agent/jobs/{claim['job_id']}/complete",
        headers={**AGENT_HEADERS, "x-claim-token": claim["claim_token"]},
        json={"summary": "重复提交", "notes": [{"title": "不应重复"}]},
    )
    assert repeated.status_code == 200
    assert repeated.json()["idempotent"] is True
    assert repeated.json()["note_ids"] == [note_id]

    source = client.get(f"/api/sources/{source_id}")
    assert source.status_code == 200
    assert source.json()["counts"]["pending"] == 1
    assert source.json()["user_state"] == "pending"
    assert source.json()["notes"][0]["review_status"] == "pending"
    assert source.json()["title"] == "完整链路视频"
    assert source.json()["transcript_text"] == "这是回写字幕文本。"
    assert len(source.json()["sections"]) == 1
    assert source.json()["sections"][0]["title"] == "第一章"
    assert source.json()["notes"][0]["anchor_quote"] == "回写字幕"
    assert source.json()["notes"][0]["anchor_start"] == 2
    assert source.json()["notes"][0]["anchor_end"] == 6

    assert client.post(f"/api/notes/{note_id}/accept").status_code == 200
    topic = client.post("/api/topics", json={"name": "测试主题", "description": "用于 API 测试"}).json()
    linked = client.post(f"/api/notes/{note_id}/link-topic", json={"topic_id": topic["id"], "relation_type": "primary"})
    assert linked.status_code == 200
    assert linked.json()["review_status"] == "accepted"
    assert linked.json()["primary_topic_id"] == topic["id"]
    source_after_link = client.get(f"/api/sources/{source_id}")
    assert source_after_link.json()["counts"]["classified"] == 1
    assert source_after_link.json()["counts"]["unassigned"] == 0
    assert source_after_link.json()["user_state"] == "processed"

    topic_detail = client.get(f"/api/topics/{topic['id']}")
    assert topic_detail.status_code == 200
    assert [note["id"] for note in topic_detail.json()["notes"]] == [note_id]

    research = client.post(f"/api/topics/{topic['id']}/research", json={"question": "继续研究测试主题", "scope": "topic"})
    assert research.status_code == 200
    assert research.json()["status"] == "pending"


def test_agent_expired_lease_can_be_reclaimed_and_retried(client: TestClient) -> None:
    login(client)
    created = client.post(
        "/api/ingest/feishu",
        headers=AGENT_HEADERS,
        json={"content": "【租约恢复测试-哔哩哔哩】 https://www.bilibili.com/video/BV1lease", "external_message_id": "lease-message-1"},
    )
    assert created.status_code == 200

    first = client.post("/api/agent/jobs/claim", headers={**AGENT_HEADERS, "x-device-id": "device-one"}).json()
    assert first["claimed"] is True
    with SessionLocal() as db:
        job = db.get(Job, first["job_id"])
        assert job is not None
        job.lease_expires_at = utcnow() - __import__("datetime").timedelta(seconds=1)
        db.commit()

    second = client.post("/api/agent/jobs/claim", headers={**AGENT_HEADERS, "x-device-id": "device-two"})
    assert second.status_code == 200
    reclaimed = second.json()
    assert reclaimed["claimed"] is True
    assert reclaimed["claim_count"] == 2
    assert reclaimed["claim_token"] != first["claim_token"]

    failed = client.post(
        f"/api/agent/jobs/{reclaimed['job_id']}/fail",
        headers={**AGENT_HEADERS, "x-claim-token": reclaimed["claim_token"]},
        json={"error_message": "simulated recoverable failure", "retryable": True},
    )
    assert failed.status_code == 200
    assert failed.json()["status"] == "retry_pending"

    with SessionLocal() as db:
        device = db.get(Device, "device-two")
        assert device is not None
        assert device.status in {"online", "busy"}


def test_note_deepening_chat_persists_conversation(client: TestClient, monkeypatch) -> None:
    login(client)
    created = client.post("/api/quick-input", json={"content": "用于深入对话测试的灵感"}).json()
    with SessionLocal() as db:
        note = AiNote(
            source_id=created["source_id"],
            title="测试深入笔记",
            content="初步结论需要继续接受质疑。",
            original_excerpt="初步结论需要继续接受质疑。",
            origin_type="ai_summary",
        )
        db.add(note)
        db.commit()
        note_id = note.id

    class FakeAdapter:
        def generate_text(self, *args, **kwargs):
            del args, kwargs
            return type("Result", (), {"text": "这是继续深入后的分析。\n\n下一步问题：证据在哪里？"})()

    monkeypatch.setattr(main_module, "build_deepening_adapter", lambda: FakeAdapter())
    started = client.post(f"/api/notes/{note_id}/grilling/start", json={})
    assert started.status_code == 200
    session_id = started.json()["id"]
    assert started.json()["note_id"] == note_id

    chat = client.post(
        f"/api/grilling/{session_id}/chat",
        json={"message": "我认为这个结论忽略了个体差异。"},
    )
    assert chat.status_code == 200
    body = chat.json()
    assert "继续深入后的分析" in body["assistant_message"]
    assert body["current_round"] == 1
    assert [item["role"] for item in body["transcript"]] == ["user", "assistant"]

    second = client.post(
        f"/api/grilling/{session_id}/chat",
        json={"message": "那什么样的证据才能支持或推翻它？"},
    )
    assert second.status_code == 200
    assert second.json()["current_round"] == 2
    with SessionLocal() as db:
        stored = db.get(AiNote, note_id)
        assert stored is not None
        assert "个体差异" in stored.deepening_text
        assert "证据" in stored.deepening_text


def test_grilling_is_not_limited_to_three_rounds(client: TestClient) -> None:
    login(client)
    created = client.post("/api/quick-input", json={"content": "一个用于追问测试的灵感"}).json()
    started = client.post(f"/api/sources/{created['source_id']}/grilling/start", json={})
    assert started.status_code == 200
    session_id = started.json()["id"]
    for number in range(5):
        round_response = client.post(
            f"/api/grilling/{session_id}/round",
            json={"questions": [{"question": f"问题 {number + 1}", "suggested_answer": "建议答案"}], "answers": ["用户回答"]},
        )
        assert round_response.status_code == 200
        assert round_response.json()["current_round"] == number + 1
    finished = client.post(f"/api/grilling/{session_id}/finish", json={"summary": "完成"})
    assert finished.status_code == 200


def test_reject_reason_is_recorded_and_profile_can_be_rebuilt(client: TestClient, monkeypatch) -> None:
    login(client)
    created = client.post("/api/quick-input", json={"content": "用于反馈闭环的随想"}).json()
    with SessionLocal() as db:
        note = AiNote(source_id=created["source_id"], title="视频含商业推广", content="这是广告信息", origin_type="ai_summary")
        db.add(note)
        db.commit()
        note_id = note.id

    rejected = client.post(f"/api/notes/{note_id}/reject", json={"reason": "商业推广对我的学习目标没有价值"})
    assert rejected.status_code == 200
    assert rejected.json()["review_status"] == "rejected"

    feedback = client.get("/api/learning/feedback", params={"action": "rejected"}).json()["items"]
    assert len(feedback) == 1
    assert feedback[0]["reason"] == "商业推广对我的学习目标没有价值"
    with SessionLocal() as db:
        assert db.scalar(select(LearningFeedback).where(LearningFeedback.note_id == note_id)) is not None

    class FakeAdapter:
        def generate_text(self, prompt: str, **kwargs):
            assert "商业推广" in prompt
            return type("Result", (), {"text": "## 学习偏好\n- 避免商业推广和空泛结论"})()

    monkeypatch.setattr(main_module, "build_deepening_adapter", lambda: FakeAdapter())
    rebuilt = client.post("/api/learning/profile/rebuild", json={"limit": 20})
    assert rebuilt.status_code == 200
    assert rebuilt.json()["profile"]["version"] == 1
    latest = client.get("/api/learning/profile/latest")
    assert latest.status_code == 200
    assert "商业推广" in latest.json()["profile"]["content"]
    with SessionLocal() as db:
        assert db.scalar(select(LearningProfile)) is not None


def test_replace_pending_notes_keeps_accepted_and_raw_source(client: TestClient) -> None:
    login(client)
    created = client.post("/api/quick-input", json={"content": "【重新聚合测试-哔哩哔哩】 https://www.bilibili.com/video/BV1replace"}).json()
    source_id = created["source_id"]
    with SessionLocal() as db:
        old_pending = AiNote(source_id=source_id, title="旧待审核", content="重复内容")
        accepted = AiNote(source_id=source_id, title="已采纳保留", content="重要内容", review_status="accepted")
        db.add_all([old_pending, accepted])
        job = db.scalar(select(Job).where(Job.source_id == source_id))
        assert job is not None
        job.input_json = json.dumps({"source_id": source_id, "replace_pending": True}, ensure_ascii=False)
        db.commit()
        old_pending_id = old_pending.id
        accepted_id = accepted.id

    claim = client.post("/api/agent/jobs/claim", headers={**AGENT_HEADERS, "x-device-id": "replace-device"})
    assert claim.status_code == 200
    claim_data = claim.json()
    assert claim_data["claimed"] is True
    completed = client.post(
        f"/api/agent/jobs/{claim_data['job_id']}/complete",
        headers={**AGENT_HEADERS, "x-claim-token": claim_data["claim_token"]},
        json={
            "summary": "重新分析",
            "transcript_text": "完整字幕",
            "sections": [{"title": "唯一章节", "summary": "章节摘要", "end_quote": "完整字幕"}],
            "notes": [
                {"title": "聚合后的新结论", "content": "合并重复主题", "original_excerpt": "完整字幕"},
                {"title": "同锚点重复结论", "content": "应合并进上一张卡", "original_excerpt": "完整字幕"},
            ],
        },
    )
    assert completed.status_code == 200
    assert completed.json()["deleted_pending_notes"] == 1
    assert len(completed.json()["note_ids"]) == 1

    with SessionLocal() as db:
        assert db.get(AiNote, old_pending_id) is None
        assert db.get(AiNote, accepted_id) is not None
        remaining = db.scalars(select(AiNote).where(AiNote.source_id == source_id)).all()
        titles = {item.title for item in remaining}
        assert titles == {"已采纳保留", "聚合后的新结论"}
        merged = next(item for item in remaining if item.title == "聚合后的新结论")
        assert "补充：" in merged.content
        assert merged.anchor_quote == "完整字幕"
