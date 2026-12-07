from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from personal_ai_os.db import SessionLocal, init_db  # noqa: E402
from personal_ai_os.models import AiNote, Domain, NoteTopic, RawMessage, Source, SourceMessage, Topic  # noqa: E402


def main() -> int:
    init_db()
    with SessionLocal() as db:
        source = db.query(Source).filter(Source.title.like("%下一代学什么%")).first()
        if not source:
            source = Source(canonical_key="demo:ai-education", title="AI时代，下一代学什么？", source_type="video", platform="Bilibili", summary="AI时代基础学科仍然重要，复杂任务更依赖领域基础和人的判断力。", processing_status="pending_review", processing_stage="pending_review", progress=100)
            db.add(source)
            db.flush()
            message = RawMessage(external_message_id="demo-message", content="https://www.bilibili.com/video/BV1demo", input_type="video", source_platform="Bilibili", processing_status="parsed")
            db.add(message)
            db.flush()
            db.add(SourceMessage(raw_message_id=message.id, source_id=source.id))
        if not db.query(AiNote).filter(AiNote.source_id == source.id).count():
            notes = [
                ("普通人和高手使用 AI 的差距？", "任务越复杂，领域基础知识、判断力和验证能力越重要。AI 会放大基础能力的差距，而不是消除它。", "question", "ai_extension", "AI推测", "pending"),
                ("基础学科仍然重要", "复杂任务更依赖数学、生物、逻辑和表达能力。基础学科提供的是判断框架，而不是具体答案。", "conclusion", "material", "原文", "accepted"),
                ("AI会迁移到哪些基础科研领域？", "可能从 coding 逐步向生物、材料、数学等基础科研迁移，但迁移速度和可预测性仍不确定。", "question", "ai_extension", "AI推测", "pending"),
                ("下一代需要学习什么", "需要同时保留基础学科、广泛体验和 AI 使用能力，避免只学习工具操作。", "conclusion", "ai_summary", "归纳", "pending"),
                ("AI 家教能缩短学习周期吗？", "可能缩短基础知识的获取周期，但长期迁移仍依赖练习、反馈和真实场景。", "question", "ai_extension", "AI推测", "accepted"),
                ("工具技能会快速过时", "具体工具操作会快速变化，底层问题定义和验证能力更稳定。", "conclusion", "material", "原文", "rejected"),
            ]
            for title, content, form, origin, basis, status in notes:
                db.add(AiNote(source_id=source.id, title=title, content=content, original_excerpt="复杂任务更依赖底层知识和现场判断。", source_location="视频 03:21 - 04:10", content_form=form, origin_type=origin, answer_basis=basis, review_status=status, confidence="medium", ai_original_json=json.dumps({"title": title}, ensure_ascii=False)))
        domain = db.query(Domain).filter_by(name="AI与个人成长").first()
        if not domain:
            domain = Domain(name="AI与个人成长", description="AI 对学习、工作和个人能力的影响")
            db.add(domain)
            db.flush()
        topic = db.query(Topic).filter_by(name="AI时代的个人学习").first()
        if not topic:
            topic = Topic(domain_id=domain.id, name="AI时代的个人学习", node_type="topic", description="研究 AI 时代的学习方式、基础能力与工具使用边界。", scope="个人学习、基础学科、AI协作与长期能力。", status="active", created_from="demo")
            db.add(topic)
            db.flush()
        child = db.query(Topic).filter_by(name="基础能力与AI协作").first()
        if not child:
            child = Topic(domain_id=domain.id, parent_id=topic.id, name="基础能力与AI协作", node_type="subtopic", description="研究基础学科和 AI 使用能力之间的关系。", status="active", created_from="demo")
            db.add(child)
            db.flush()
        accepted = db.query(AiNote).filter(AiNote.source_id == source.id, AiNote.review_status == "accepted").first()
        if accepted and not db.query(NoteTopic).filter_by(note_id=accepted.id, topic_id=child.id).first():
            db.add(NoteTopic(note_id=accepted.id, topic_id=child.id, relation_type="primary"))
            accepted.topic_status = "linked"
        db.commit()
    print("demo seeded")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
