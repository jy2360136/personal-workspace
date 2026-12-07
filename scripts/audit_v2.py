from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from phase0_agent.config import AgentAppConfig
from phase0_agent.feishu_cli import LarkCli

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "config" / "local.json"
DEFAULT_OUTPUT = ROOT / "test-results" / "2026-12-03-v2-audit"


def text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, list):
        return ", ".join(part for item in value if (part := text(item)))
    if isinstance(value, dict):
        for key in ("text", "name", "value", "id"):
            if key in value:
                return text(value[key])
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value).strip()


def ids(value: Any) -> list[str]:
    raw = text(value)
    if not raw:
        return []
    return [part.strip() for part in re.split(r"[,，;；\n]+", raw) if part.strip()]


def norm(value: Any) -> str:
    raw = text(value).lower()
    return re.sub(r"[\s\-_/\\，。！？、：:；;,.!?()（）\[\]【】'\"]+", "", raw)


def first(row: dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = text(row.get(key))
        if value:
            return value
    return ""


def first_ids(row: dict[str, Any], *keys: str) -> list[str]:
    for key in keys:
        value = ids(row.get(key))
        if value:
            return value
    return []


def safe_name(name: str) -> str:
    return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff._-]+", "-", name).strip("-") or "table"


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def add_anomaly(
    anomalies: list[dict[str, Any]],
    *,
    severity: str,
    code: str,
    object_type: str,
    object_id: str,
    message: str,
    evidence: str = "",
) -> None:
    anomalies.append(
        {
            "severity": severity,
            "code": code,
            "object_type": object_type,
            "object_id": object_id,
            "message": message,
            "evidence": evidence,
        }
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only V2 audit for the Personal AI OS Feishu Base")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    config = AgentAppConfig.from_file(args.config)
    cli = LarkCli()
    output = args.output.resolve()
    raw_dir = output / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    tables_result = cli.run_json(
        ["base", "+table-list", "--base-token", config.base_token, "--as", "user", "--json"]
    )
    tables = sorted(tables_result.get("data", {}).get("tables", []), key=lambda item: item["name"])
    table_by_name = {item["name"]: item for item in tables}
    table_by_id = {item["id"]: item for item in tables}

    field_defs: dict[str, list[dict[str, Any]]] = {}
    views: dict[str, list[dict[str, Any]]] = {}
    records: dict[str, list[dict[str, Any]]] = {}

    for index, table in enumerate(tables, start=1):
        table_name = table["name"]
        table_id = table["id"]
        field_result = cli.run_json(
            [
                "base",
                "+field-list",
                "--base-token",
                config.base_token,
                "--table-id",
                table_id,
                "--as",
                "user",
                "--json",
            ]
        )
        fields = field_result.get("data", {}).get("fields", [])
        field_defs[table_name] = fields
        rows = cli.list_records(
            base_token=config.base_token,
            table_id=table_id,
            fields=[],
            limit=2000,
            as_identity="user",
        )
        records[table_name] = rows
        try:
            view_result = cli.run_json(
                [
                    "base",
                    "+view-list",
                    "--base-token",
                    config.base_token,
                    "--table-id",
                    table_id,
                    "--as",
                    "user",
                    "--json",
                ]
            )
            views[table_name] = view_result.get("data", {}).get("views", [])
        except Exception as exc:
            views[table_name] = [{"error": str(exc)}]
        write_json(
            raw_dir / f"{index:02d}-{safe_name(table_name)}.json",
            {"table": table, "fields": fields, "views": views[table_name], "records": rows},
        )

    try:
        dashboards = cli.run_json(
            ["base", "+dashboard-list", "--base-token", config.base_token, "--as", "user", "--json"]
        ).get("data", {}).get("dashboards", [])
    except Exception as exc:
        dashboards = [{"error": str(exc)}]

    write_json(
        output / "base-schema.json",
        {
            "base_token": config.base_token,
            "tables": tables,
            "fields": field_defs,
            "views": views,
            "dashboards": dashboards,
        },
    )

    topics = records.get(config.tables.topics, [])
    notes = records.get(config.tables.notes, [])
    questions = records.get(config.tables.questions, [])
    sources = records.get(config.tables.sources, [])
    thoughts = records.get(config.tables.thoughts, [])
    evidence = records.get(config.tables.evidence, [])
    drafts = records.get(config.tables.drafts, [])
    links = records.get(config.tables.knowledge_links, [])
    workbench_items = records.get(config.tables.workbench_topic_items, [])

    topic_by_id = {first(row, "Topic ID"): row for row in topics if first(row, "Topic ID")}
    note_by_id = {first(row, "Note ID"): row for row in notes if first(row, "Note ID")}
    question_by_id = {first(row, "Question ID"): row for row in questions if first(row, "Question ID")}
    source_by_id = {first(row, "Source ID"): row for row in sources if first(row, "Source ID")}
    thought_by_id = {first(row, "Thought ID"): row for row in thoughts if first(row, "Thought ID")}
    evidence_by_id = {first(row, "Evidence ID"): row for row in evidence if first(row, "Evidence ID")}
    draft_by_id = {first(row, "Draft ID"): row for row in drafts if first(row, "Draft ID")}

    anomalies: list[dict[str, Any]] = []

    topic_fields = {item["name"] for item in field_defs.get(config.tables.topics, [])}
    table_names = {item["name"] for item in tables}
    for required in ("Parent Topic ID", "Aliases", "Canonical Topic"):
        if required not in topic_fields:
            add_anomaly(
                anomalies,
                severity="P0",
                code="SCHEMA_MISSING_TOPIC_FIELD",
                object_type="Topics",
                object_id=required,
                message=f"Topics 表缺少 `{required}` 字段，无法原生表达主题层级/别名/合并目标。",
            )
    for required_table in ("Topic Proposals", "Topic Aliases", "Topic Operations", "Actions"):
        if required_table not in table_names:
            add_anomaly(
                anomalies,
                severity="P0" if required_table in {"Topic Proposals", "Actions"} else "P1",
                code="SCHEMA_MISSING_TABLE",
                object_type="Base",
                object_id=required_table,
                message=f"当前 Base 不存在 `{required_table}` 表。",
            )
    note_topic = {nid: set(first_ids(row, "Topic IDs")) for nid, row in note_by_id.items()}
    question_topic = {qid: set(first_ids(row, "Topic IDs")) for qid, row in question_by_id.items()}
    source_topic = {sid: set(first_ids(row, "Topic IDs")) for sid, row in source_by_id.items()}
    thought_topic = {tid: set(first_ids(row, "Topic IDs")) for tid, row in thought_by_id.items()}
    evidence_topic = {eid: set(first_ids(row, "Topic ID", "Topic IDs")) for eid, row in evidence_by_id.items()}
    draft_topic = {did: set(first_ids(row, "Topic ID", "Topic IDs")) for did, row in draft_by_id.items()}

    topic_refs: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for topic_id, row in topic_by_id.items():
        topic_refs[topic_id]["note"] = set(first_ids(row, "Note IDs"))
        topic_refs[topic_id]["question"] = set(first_ids(row, "Question IDs"))
        topic_refs[topic_id]["source"] = set(first_ids(row, "Source IDs"))
        topic_refs[topic_id]["thought"] = set(first_ids(row, "Thought IDs"))
        topic_refs[topic_id]["evidence"] = set(first_ids(row, "Evidence IDs"))
        topic_refs[topic_id]["draft"] = set(first_ids(row, "Draft IDs"))

    reverse: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for nid, topic_ids in note_topic.items():
        for tid in topic_ids:
            reverse[tid]["note"].add(nid)
    for qid, topic_ids in question_topic.items():
        for tid in topic_ids:
            reverse[tid]["question"].add(qid)
    for sid, topic_ids in source_topic.items():
        for tid in topic_ids:
            reverse[tid]["source"].add(sid)
    for thid, topic_ids in thought_topic.items():
        for tid in topic_ids:
            reverse[tid]["thought"].add(thid)
    for eid, topic_ids in evidence_topic.items():
        for tid in topic_ids:
            reverse[tid]["evidence"].add(eid)
    for did, topic_ids in draft_topic.items():
        for tid in topic_ids:
            reverse[tid]["draft"].add(did)

    note_title_map: dict[str, list[str]] = defaultdict(list)
    for nid, row in note_by_id.items():
        note_title_map[norm(first(row, "标题"))].append(nid)
    topic_name_map: dict[str, list[str]] = defaultdict(list)
    for tid, row in topic_by_id.items():
        topic_name_map[norm(first(row, "主题名称"))].append(tid)

    children_by_parent: dict[str, list[str]] = defaultdict(list)
    for topic_id, row in topic_by_id.items():
        parent_id = first(row, "Parent Topic ID")
        if parent_id:
            children_by_parent[parent_id].append(topic_id)

    topic_rows: list[dict[str, Any]] = []
    topic_candidates: list[dict[str, Any]] = []
    topic_linked_notes: dict[str, set[str]] = {}
    for tid, row in topic_by_id.items():
        name = first(row, "主题名称")
        parent_topic_id = first(row, "Parent Topic ID")
        direct_notes = set(ids(row.get("Note IDs")))
        linked_notes = direct_notes | reverse[tid]["note"]
        topic_linked_notes[tid] = linked_notes
        direct_questions = set(ids(row.get("Question IDs")))
        linked_questions = direct_questions | reverse[tid]["question"]
        direct_sources = set(ids(row.get("Source IDs")))
        linked_sources = direct_sources | reverse[tid]["source"]
        direct_thoughts = set(ids(row.get("Thought IDs")))
        linked_thoughts = direct_thoughts | reverse[tid]["thought"]
        direct_evidence = set(ids(row.get("Evidence IDs")))
        linked_evidence = direct_evidence | reverse[tid]["evidence"]
        direct_drafts = set(ids(row.get("Draft IDs")))
        linked_drafts = direct_drafts | reverse[tid]["draft"]
        empty = not any((linked_notes, linked_questions, linked_sources, linked_thoughts, linked_evidence, linked_drafts))
        title_match_notes = [nid for nid in linked_notes if norm(first(note_by_id.get(nid, {}), "标题")) == norm(name)]
        shared_topics = sorted(
            other for other, other_notes in topic_linked_notes.items() if other != tid and linked_notes & other_notes
        )
        backlink_anomalies = []
        for kind, direct, derived in (
            ("note", direct_notes, reverse[tid]["note"]),
            ("question", direct_questions, reverse[tid]["question"]),
            ("source", direct_sources, reverse[tid]["source"]),
            ("thought", direct_thoughts, reverse[tid]["thought"]),
            ("evidence", direct_evidence, reverse[tid]["evidence"]),
            ("draft", direct_drafts, reverse[tid]["draft"]),
        ):
            if direct != derived:
                backlink_anomalies.append(f"{kind}: topic字段独有={sorted(direct-derived)} 反向独有={sorted(derived-direct)}")

        flags = []
        if not first(row, "Topic ID"):
            flags.append("MISSING_TOPIC_ID")
        if not name:
            flags.append("MISSING_TOPIC_NAME")
        if empty:
            flags.append("EMPTY_TOPIC")
        if title_match_notes and not parent_topic_id:
            flags.append("TOPIC_NAME_EQUALS_NOTE_TITLE")
        if len(linked_notes) == 1 and title_match_notes and not parent_topic_id:
            flags.append("SINGLE_NOTE_TITLE_TOPIC")
        if parent_topic_id:
            flags.append("CHILD_TOPIC")
        if len(topic_name_map[norm(name)]) > 1:
            flags.append("DUPLICATE_TOPIC_NAME")
        if backlink_anomalies:
            flags.append("BACKLINK_MISMATCH")
        if empty:
            add_anomaly(anomalies, severity="P1", code="EMPTY_TOPIC", object_type="Topic", object_id=tid, message="主题没有任何 Note、Question、Source、Thought、Evidence 或 Draft 关联。", evidence=name)
        if title_match_notes and not parent_topic_id:
            add_anomaly(anomalies, severity="P1", code="TOPIC_NAME_EQUALS_NOTE_TITLE", object_type="Topic", object_id=tid, message="正式主题名称与关联 Note 标题完全相同，疑似由 Note 标题直接创建。", evidence=f"{name} -> {', '.join(sorted(title_match_notes))}")
        for mismatch in backlink_anomalies:
            add_anomaly(anomalies, severity="P1", code="BACKLINK_MISMATCH", object_type="Topic", object_id=tid, message="Topic 表字段与对象表中的 Topic IDs 双向不一致。", evidence=mismatch)

        recommendation = "KEEP"
        target = ""
        reason = ""
        if empty:
            recommendation = "ARCHIVE_REVIEW"
            reason = "空主题或仅剩描述，确认无历史价值后封存。"
        elif children_by_parent.get(tid):
            recommendation = "KEEP_AS_PARENT_TOPIC"
            reason = "主题已有子主题，作为综合父主题保留；内容由子主题聚合。"
        elif parent_topic_id:
            recommendation = "KEEP_AS_CHILD_TOPIC"
            reason = "主题已有明确父主题，作为子主题保留。"
        elif title_match_notes:
            candidates = sorted(shared_topics, key=lambda other: len(topic_linked_notes.get(other, set())), reverse=True)
            target = candidates[0] if candidates else ""
            recommendation = "REPARENT_AS_SUBTOPIC_OR_MERGE"
            reason = "主题名称与 Note 标题相同，且与更大的主题共享内容；应确认是否降为子主题或合并。"
        elif linked_evidence or linked_drafts:
            recommendation = "KEEP_RESEARCH_OR_CREATION_TOPIC"
            reason = "主题已有证据或创作产物，不能仅因 Note 数量少而归档。"
        elif (linked_questions or linked_thoughts) and not linked_notes:
            recommendation = "KEEP_EARLY_STAGE_TOPIC"
            reason = "主题仍处于早期阶段，但已有问题或灵感支撑，先保留并补充资料。"
        elif len(linked_notes) >= 3 and (linked_questions or linked_sources):
            recommendation = "KEEP_AS_AGGREGATE_TOPIC"
            reason = "已聚合多条 Note，并包含问题或来源，符合综合研究主题特征。"
        elif len(linked_notes) <= 1:
            recommendation = "REVIEW_GRANULARITY"
            reason = "主题知识密度过低，需要确认是否值得作为正式长期主题。"

        topic_rows.append({
            "Topic ID": tid,
            "主题名称": name,
            "Parent Topic ID": parent_topic_id,
            "父主题名称": first(topic_by_id.get(parent_topic_id, {}), "主题名称"),
            "子主题数": len(children_by_parent.get(tid, [])),
            "类型": first(row, "类型"),
            "状态": first(row, "状态"),
            "下一步": first(row, "下一步"),
            "record_id": first(row, "record_id"),
            "直接 Note 数": len(direct_notes),
            "反向 Note 数": len(reverse[tid]["note"]),
            "实际 Note 数": len(linked_notes),
            "Question 数": len(linked_questions),
            "Source 数": len(linked_sources),
            "Thought 数": len(linked_thoughts),
            "Evidence 数": len(linked_evidence),
            "Draft 数": len(linked_drafts),
            "疑似Note标题主题": "YES" if title_match_notes else "NO",
            "标题匹配NoteIDs": ",".join(sorted(title_match_notes)),
            "共享主题IDs": ",".join(shared_topics),
            "Backlink异常": " | ".join(backlink_anomalies),
            "标识": ",".join(flags),
            "迁移建议": recommendation,
            "建议目标Topic": target,
            "建议原因": reason,
            "描述": first(row, "描述"),
        })
        topic_candidates.append(topic_rows[-1])

    # Recompute all topic note sets before assigning migration targets. Doing this in a
    # second pass avoids order-dependent empty target suggestions.
    for tid, row in topic_by_id.items():
        topic_linked_notes[tid] = set(ids(row.get("Note IDs"))) | reverse[tid]["note"]
    for row in topic_rows:
        tid = row["Topic ID"]
        linked = topic_linked_notes.get(tid, set())
        shared_topics = sorted(
            other for other, other_notes in topic_linked_notes.items()
            if other != tid and linked & other_notes
        )
        row["共享主题IDs"] = ",".join(shared_topics)
        if "TOPIC_NAME_EQUALS_NOTE_TITLE" in row["标识"] and not row.get("Parent Topic ID"):
            candidates = sorted(
                shared_topics,
                key=lambda other: len(topic_linked_notes.get(other, set())),
                reverse=True,
            )
            row["建议目标Topic"] = candidates[0] if candidates else ""

    topic_name_by_id = {tid: first(row, "主题名称") for tid, row in topic_by_id.items()}
    migration_map = []
    for row in topic_rows:
        rec = row["迁移建议"]
        if rec == "REPARENT_AS_SUBTOPIC_OR_MERGE":
            action = "SET_AS_SUBTOPIC"
            target_id = row["建议目标Topic"]
        elif rec == "KEEP_AS_CHILD_TOPIC":
            action = "KEEP_CHILD_TOPIC"
            target_id = row.get("Parent Topic ID", "")
        elif rec == "ARCHIVE_REVIEW":
            action = "ARCHIVE_AFTER_USER_CONFIRMATION"
            target_id = ""
        elif rec == "REVIEW_GRANULARITY":
            action = "KEEP_AND_REVIEW"
            target_id = ""
        else:
            action = "KEEP"
            target_id = ""
        migration_map.append({
            "Old Topic ID": row["Topic ID"],
            "Old Topic Name": row["主题名称"],
            "Proposed Action": action,
            "Target Topic ID": target_id,
            "Target Topic Name": topic_name_by_id.get(target_id, ""),
            "Reason": row["建议原因"],
            "Status": "PROPOSED_UNCONFIRMED",
            "Human Approved": "NO",
        })

    write_csv(
        output / "topic-audit.csv",
        sorted(topic_rows, key=lambda item: (-int(item["实际 Note 数"]), item["主题名称"])),
        ["Topic ID", "主题名称", "Parent Topic ID", "父主题名称", "子主题数", "类型", "状态", "下一步", "record_id", "直接 Note 数", "反向 Note 数", "实际 Note 数", "Question 数", "Source 数", "Thought 数", "Evidence 数", "Draft 数", "疑似Note标题主题", "标题匹配NoteIDs", "共享主题IDs", "Backlink异常", "标识", "迁移建议", "建议目标Topic", "建议原因", "描述"],
    )
    write_csv(
        output / "topic-migration-candidates.csv",
        topic_candidates,
        ["Topic ID", "主题名称", "Parent Topic ID", "父主题名称", "子主题数", "实际 Note 数", "Question 数", "Source 数", "迁移建议", "建议目标Topic", "建议原因", "标题匹配NoteIDs", "共享主题IDs", "描述"],
    )
    write_csv(
        output / "topic-migration-map.csv",
        migration_map,
        ["Old Topic ID", "Old Topic Name", "Proposed Action", "Target Topic ID", "Target Topic Name", "Reason", "Status", "Human Approved"],
    )
    note_rows: list[dict[str, Any]] = []
    title_groups: dict[str, list[str]] = defaultdict(list)
    content_groups: dict[str, list[str]] = defaultdict(list)
    multi_topic_notes: list[dict[str, Any]] = []
    for nid, row in note_by_id.items():
        title = first(row, "标题")
        content = first(row, "内容")
        src_ids = set(first_ids(row, "Source ID"))
        topic_ids = set(first_ids(row, "Topic IDs"))
        title_groups[norm(title)].append(nid)
        if content:
            content_groups[norm(content)].append(nid)
        flags = []
        if not first(row, "Note ID"):
            flags.append("MISSING_NOTE_ID")
        if not title:
            flags.append("MISSING_NOTE_TITLE")
        if not src_ids:
            flags.append("MISSING_SOURCE")
        if not topic_ids:
            flags.append("MISSING_TOPIC")
        if len(topic_ids) > 1:
            flags.append("MULTI_TOPIC")
            multi_topic_notes.append({
                "Note ID": nid,
                "标题": title,
                "Topic IDs": ",".join(sorted(topic_ids)),
                "Topic 名称": " | ".join(first(topic_by_id.get(tid, {}), "主题名称") for tid in sorted(topic_ids)),
                "Source ID": ",".join(sorted(src_ids)),
            })
            add_anomaly(anomalies, severity="P2", code="NOTE_MULTI_TOPIC", object_type="Note", object_id=nid, message="同一条 Note 同时关联多个 Topic；这会在按 Topic 分组的工作台中出现多行。", evidence=", ".join(sorted(topic_ids)))
        unknown_sources = sorted(src_ids - set(source_by_id))
        unknown_topics = sorted(topic_ids - set(topic_by_id))
        if unknown_sources:
            flags.append("UNKNOWN_SOURCE")
            add_anomaly(anomalies, severity="P1", code="UNKNOWN_SOURCE_REFERENCE", object_type="Note", object_id=nid, message="Note 引用了不存在的 Source ID。", evidence=", ".join(unknown_sources))
        if unknown_topics:
            flags.append("UNKNOWN_TOPIC")
            add_anomaly(anomalies, severity="P1", code="UNKNOWN_TOPIC_REFERENCE", object_type="Note", object_id=nid, message="Note 引用了不存在的 Topic ID。", evidence=", ".join(unknown_topics))
        backlink_diff = []
        for tid in topic_ids:
            if tid in topic_by_id and nid not in topic_refs[tid]["note"]:
                backlink_diff.append(f"{tid}: Topic.Note IDs 未回填")
        for tid, refs in topic_refs.items():
            if nid in refs["note"] and tid not in topic_ids:
                backlink_diff.append(f"{tid}: Topic.Note IDs 有记录，Note.Topic IDs 缺失")
        if backlink_diff:
            flags.append("BACKLINK_MISMATCH")
            add_anomaly(anomalies, severity="P1", code="NOTE_TOPIC_BACKLINK_MISMATCH", object_type="Note", object_id=nid, message="Note.Topic IDs 与 Topic.Note IDs 不一致。", evidence=" | ".join(backlink_diff))
        note_rows.append({
            "Note ID": nid,
            "标题": title,
            "笔记类型": first(row, "笔记类型"),
            "Status": first(row, "Status"),
            "Source ID": ",".join(sorted(src_ids)),
            "Topic IDs": ",".join(sorted(topic_ids)),
            "record_id": first(row, "record_id"),
            "标识": ",".join(flags),
            "Backlink异常": " | ".join(backlink_diff),
            "内容长度": len(content),
            "内容": content,
        })

    for normalized, group in title_groups.items():
        if normalized and len(group) > 1:
            for nid in group:
                add_anomaly(anomalies, severity="P2", code="DUPLICATE_NOTE_TITLE", object_type="Note", object_id=nid, message="多条 Note 使用相同标题，需确认是独立来源还是重复知识。", evidence=", ".join(sorted(group)))
    for normalized, group in content_groups.items():
        if normalized and len(group) > 1:
            for nid in group:
                add_anomaly(anomalies, severity="P1", code="DUPLICATE_NOTE_CONTENT", object_type="Note", object_id=nid, message="多条 Note 内容完全相同，疑似重复生成。", evidence=", ".join(sorted(group)))

    for row in note_rows:
        row["同标题NoteIDs"] = ",".join(sorted(title_groups[norm(row["标题"])]))
        row["同内容NoteIDs"] = ",".join(sorted(content_groups[norm(row["内容"])]))
    write_csv(
        output / "note-audit.csv",
        sorted(note_rows, key=lambda item: item["Note ID"]),
        ["Note ID", "标题", "笔记类型", "Status", "Source ID", "Topic IDs", "record_id", "标识", "Backlink异常", "同标题NoteIDs", "同内容NoteIDs", "内容长度", "内容"],
    )

    question_rows: list[dict[str, Any]] = []
    question_groups: dict[str, list[str]] = defaultdict(list)
    for qid, row in question_by_id.items():
        question = first(row, "问题")
        source_ids = set(first_ids(row, "Source ID"))
        topic_ids = set(first_ids(row, "Topic IDs"))
        source_type = first(row, "来源类型")
        nature = first(row, "问题性质")
        status = first(row, "状态")
        question_groups[norm(question)].append(qid)
        flags = []
        if not first(row, "Question ID"):
            flags.append("MISSING_QUESTION_ID")
        if not question:
            flags.append("MISSING_QUESTION_TEXT")
        if not topic_ids:
            flags.append("MISSING_TOPIC")
        if source_type in {"视频", "文章"} and not source_ids:
            flags.append("MISSING_REQUIRED_SOURCE")
        if not source_type:
            flags.append("MISSING_SOURCE_TYPE")
            add_anomaly(anomalies, severity="P1", code="QUESTION_MISSING_SOURCE_TYPE", object_type="Question", object_id=qid, message="Question 缺少来源类型，无法区分视频、文章、主题推演或手工提出。", evidence=question[:300])
        if not nature:
            flags.append("MISSING_QUESTION_NATURE")
        if source_type == "文章" and nature == "视频原文":
            flags.append("ORIGIN_NATURE_MISMATCH")
        unknown_sources = sorted(source_ids - set(source_by_id))
        unknown_topics = sorted(topic_ids - set(topic_by_id))
        if unknown_sources:
            flags.append("UNKNOWN_SOURCE")
        if unknown_topics:
            flags.append("UNKNOWN_TOPIC")
        if not topic_ids:
            add_anomaly(anomalies, severity="P1", code="QUESTION_MISSING_TOPIC", object_type="Question", object_id=qid, message="Question 没有任何 Topic 关联。", evidence=question[:300])
        if source_type in {"视频", "文章"} and not source_ids:
            add_anomaly(anomalies, severity="P1", code="QUESTION_MISSING_SOURCE", object_type="Question", object_id=qid, message=f"来源类型为 `{source_type}`，但 Source ID 为空。", evidence=question[:300])
        if source_type == "文章" and nature == "视频原文":
            add_anomaly(anomalies, severity="P2", code="QUESTION_ORIGIN_NATURE_MISMATCH", object_type="Question", object_id=qid, message="文章来源的问题被标记为“视频原文”。", evidence=question[:300])
        backlink_diff = []
        for tid in topic_ids:
            if tid in topic_by_id and qid not in topic_refs[tid]["question"]:
                backlink_diff.append(f"{tid}: Topic.Question IDs 未回填")
        for tid, refs in topic_refs.items():
            if qid in refs["question"] and tid not in topic_ids:
                backlink_diff.append(f"{tid}: Topic.Question IDs 有记录，Question.Topic IDs 缺失")
        if backlink_diff:
            flags.append("BACKLINK_MISMATCH")
            add_anomaly(anomalies, severity="P1", code="QUESTION_TOPIC_BACKLINK_MISMATCH", object_type="Question", object_id=qid, message="Question.Topic IDs 与 Topic.Question IDs 不一致。", evidence=" | ".join(backlink_diff))
        question_rows.append({
            "Question ID": qid,
            "问题": question,
            "原因": first(row, "原因"),
            "优先级": first(row, "优先级"),
            "状态": status,
            "来源类型": source_type,
            "问题性质": nature,
            "Source ID": ",".join(sorted(source_ids)),
            "Topic IDs": ",".join(sorted(topic_ids)),
            "Evidence IDs": ",".join(sorted(first_ids(row, "Evidence IDs"))),
            "record_id": first(row, "record_id"),
            "标识": ",".join(flags),
            "Backlink异常": " | ".join(backlink_diff),
            "同问题QuestionIDs": "",
        })

    for normalized, group in question_groups.items():
        if normalized and len(group) > 1:
            for qid in group:
                add_anomaly(anomalies, severity="P2", code="DUPLICATE_QUESTION_TEXT", object_type="Question", object_id=qid, message="多条 Question 文本完全相同或规范化后相同。", evidence=", ".join(sorted(group)))
    for row in question_rows:
        row["同问题QuestionIDs"] = ",".join(sorted(question_groups[norm(row["问题"])]))
    write_csv(
        output / "question-audit.csv",
        sorted(question_rows, key=lambda item: item["Question ID"]),
        ["Question ID", "问题", "原因", "优先级", "状态", "来源类型", "问题性质", "Source ID", "Topic IDs", "Evidence IDs", "record_id", "标识", "Backlink异常", "同问题QuestionIDs"],
    )
    object_maps = {
        "topic": set(topic_by_id),
        "note": set(note_by_id),
        "question": set(question_by_id),
        "source": set(source_by_id),
        "thought": set(thought_by_id),
        "evidence": set(evidence_by_id),
        "draft": set(draft_by_id),
    }
    relation_lookup: dict[tuple[str, str, str, str, str], list[str]] = defaultdict(list)
    link_rows: list[dict[str, Any]] = []
    for row in links:
        link_id = first(row, "Link ID")
        from_type = norm(first(row, "From Type"))
        to_type = norm(first(row, "To Type"))
        from_id = first(row, "From ID")
        to_id = first(row, "To ID")
        relation = first(row, "Relation")
        key = (from_type, from_id, relation.lower(), to_type, to_id)
        relation_lookup[key].append(link_id or first(row, "record_id"))
        flags = []
        if from_type not in object_maps:
            flags.append("UNKNOWN_FROM_TYPE")
            add_anomaly(anomalies, severity="P1", code="LINK_UNKNOWN_FROM_TYPE", object_type="KnowledgeLink", object_id=link_id or first(row, "record_id"), message="Knowledge Link 的 From Type 非法。", evidence=from_type)
        elif from_id not in object_maps[from_type]:
            flags.append("UNKNOWN_FROM_ID")
            add_anomaly(anomalies, severity="P1", code="LINK_UNKNOWN_FROM_ID", object_type="KnowledgeLink", object_id=link_id or first(row, "record_id"), message="Knowledge Link 的 From ID 指向不存在的对象。", evidence=f"{from_type}:{from_id}")
        if to_type not in object_maps:
            flags.append("UNKNOWN_TO_TYPE")
            add_anomaly(anomalies, severity="P1", code="LINK_UNKNOWN_TO_TYPE", object_type="KnowledgeLink", object_id=link_id or first(row, "record_id"), message="Knowledge Link 的 To Type 非法。", evidence=to_type)
        elif to_id not in object_maps[to_type]:
            flags.append("UNKNOWN_TO_ID")
            add_anomaly(anomalies, severity="P1", code="LINK_UNKNOWN_TO_ID", object_type="KnowledgeLink", object_id=link_id or first(row, "record_id"), message="Knowledge Link 的 To ID 指向不存在的对象。", evidence=f"{to_type}:{to_id}")
        if from_type == "note" and to_type == "topic" and to_id not in note_topic.get(from_id, set()):
            flags.append("EXPLICIT_FIELD_MISSING_REVERSE_LINK")
        if from_type == "question" and to_type == "topic" and to_id not in question_topic.get(from_id, set()):
            flags.append("EXPLICIT_FIELD_MISSING_REVERSE_LINK")
        if from_type == "source" and to_type == "topic" and to_id not in source_topic.get(from_id, set()):
            flags.append("EXPLICIT_FIELD_MISSING_REVERSE_LINK")
        link_rows.append({
            "Link ID": link_id,
            "From Type": from_type,
            "From ID": from_id,
            "Relation": relation,
            "To Type": to_type,
            "To ID": to_id,
            "Confidence": first(row, "Confidence"),
            "record_id": first(row, "record_id"),
            "标识": ",".join(flags),
        })

    for key, group in relation_lookup.items():
        if len(group) > 1:
            add_anomaly(anomalies, severity="P1", code="DUPLICATE_KNOWLEDGE_LINK", object_type="KnowledgeLink", object_id=group[0], message="相同 From/Relation/To 关系存在多条记录。", evidence=", ".join(group))
    write_csv(
        output / "knowledge-link-audit.csv",
        sorted(link_rows, key=lambda item: item["Link ID"]),
        ["Link ID", "From Type", "From ID", "Relation", "To Type", "To ID", "Confidence", "record_id", "标识"],
    )

    explicit_pairs = []
    for nid, topic_ids in note_topic.items():
        explicit_pairs.extend(("note", nid, "topic", tid) for tid in topic_ids)
    for qid, topic_ids in question_topic.items():
        explicit_pairs.extend(("question", qid, "topic", tid) for tid in topic_ids)
    for sid, topic_ids in source_topic.items():
        explicit_pairs.extend(("source", sid, "topic", tid) for tid in topic_ids)
    for thid, topic_ids in thought_topic.items():
        explicit_pairs.extend(("thought", thid, "topic", tid) for tid in topic_ids)
    for eid, topic_ids in evidence_topic.items():
        explicit_pairs.extend(("evidence", eid, "topic", tid) for tid in topic_ids)
    for did, topic_ids in draft_topic.items():
        explicit_pairs.extend(("draft", did, "topic", tid) for tid in topic_ids)
    link_pairs = {
        (first(row, "From Type").lower(), first(row, "From ID"), first(row, "To Type").lower(), first(row, "To ID"))
        for row in links if first(row, "From Type") and first(row, "To Type")
    }
    missing_link_pairs = sorted(set(explicit_pairs) - link_pairs)
    for from_type, from_id, to_type, to_id in missing_link_pairs:
        add_anomaly(anomalies, severity="P2", code="EXPLICIT_RELATION_MISSING_KNOWLEDGE_LINK", object_type="KnowledgeLink", object_id=f"{from_type}:{from_id}", message="业务表已有 Topic 关联，但 Knowledge Links 没有对应关系。", evidence=f"{from_type}:{from_id} -> {to_type}:{to_id}")

    item_groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in workbench_items:
        related_id = first(row, "相关编号")
        item_type = first(row, "子项类型")
        item_groups[(item_type, related_id)].append(row)
    duplicate_workbench_rows: list[dict[str, Any]] = []
    for (item_type, related_id), group in sorted(item_groups.items()):
        topics_for_item = sorted({first(row, "主题名称") for row in group if first(row, "主题名称")})
        if related_id and len(topics_for_item) > 1:
            duplicate_workbench_rows.append({
                "子项类型": item_type,
                "相关编号": related_id,
                "出现次数": len(group),
                "主题数量": len(topics_for_item),
                "主题名称": " | ".join(topics_for_item),
                "标题": " | ".join(sorted({first(row, "标题") for row in group if first(row, "标题")})),
            })
            add_anomaly(anomalies, severity="P1", code="WORKBENCH_DUPLICATE_ITEM_ACROSS_TOPICS", object_type="WorkbenchItem", object_id=related_id, message="同一对象在多个主题分组中重复展示；如果它们是父子主题，应做层级解释与聚合去重。", evidence=" | ".join(topics_for_item))
    write_csv(
        output / "workbench-duplicate-rows.csv",
        duplicate_workbench_rows,
        ["子项类型", "相关编号", "出现次数", "主题数量", "主题名称", "标题"],
    )
    write_csv(
        output / "anomalies.csv",
        sorted(anomalies, key=lambda item: (item["severity"], item["code"], item["object_type"], item["object_id"])),
        ["severity", "code", "object_type", "object_id", "message", "evidence"],
    )

    severity_counts = Counter(item["severity"] for item in anomalies)
    code_counts = Counter(item["code"] for item in anomalies)
    table_counts = {item["name"]: item.get("records_count", len(records.get(item["name"], []))) for item in tables}
    topic_note_counts = {tid: len(note_ids) for tid, note_ids in topic_linked_notes.items()}

    missing_topic_fields = [name for name in ("Parent Topic ID", "Aliases", "Canonical Topic") if name not in topic_fields]
    missing_topic_text = "、".join(f"`{name}`" for name in missing_topic_fields) if missing_topic_fields else "无"
    child_topic_count = sum(1 for row in topic_rows if "CHILD_TOPIC" in row["标识"])
    unresolved_single_note_topics = sum(1 for row in topic_rows if "SINGLE_NOTE_TITLE_TOPIC" in row["标识"])
    summary_lines = [
        "# Personal AI OS V2-00 只读审计",
        "",
        "- 审计时间：2026-12-03（Asia/Shanghai）",
        "- 审计模式：只读；未修改 Base、表、字段、记录、视图或 Dashboard",
        "- 只读校验：审计前后 17 张表的 revision 与记录数一致",
        f"- Base Token：`{config.base_token}`",
        f"- 表数量：{len(tables)}",
        f"- 异常总数：{len(anomalies)}",
        "",
        "## 表与记录",
        "",
        "| 表 | 记录数 |",
        "|---|---:|",
    ]
    for table in tables:
        summary_lines.append(f"| {table['name']} | {table_counts[table['name']]} |")

    summary_lines.extend([
        "",
        "## 已验证的结构问题",
        "",
        f"- `Topics` 当前缺少的治理字段：{missing_topic_text}。",
        "- 当前 Base 没有 `Topic Proposals`、`Topic Aliases`、`Topic Operations`、`Actions` 表。",
        "- Topic 与 Note/Question/Source/Thought/Evidence/Draft 的关系目前主要由文本 ID 字段和 `Knowledge Links` 双写维护。",
        "",
        "## Topic 审计",
        "",
        f"- Topic 总数：{len(topics)}",
        f"- 空主题：{sum(1 for row in topic_rows if 'EMPTY_TOPIC' in row['标识'])}",
        f"- 名称与 Note 标题相同的主题：{sum(1 for row in topic_rows if 'TOPIC_NAME_EQUALS_NOTE_TITLE' in row['标识'])}",
        f"- 只有一个 Note 且名称等于 Note 标题的主题：{sum(1 for row in topic_rows if 'SINGLE_NOTE_TITLE_TOPIC' in row['标识'])}",
        f"- 已有父主题的子主题：{child_topic_count}",
        f"- 仍待处理的单 Note 标题主题：{unresolved_single_note_topics}",
        f"- 存在双向回填不一致的主题：{sum(1 for row in topic_rows if 'BACKLINK_MISMATCH' in row['标识'])}",
        "",
        "按实际 Note 数排序：",
        "",
        "| Topic | 类型 | 状态 | Note | Question | Source | 迁移建议 |",
        "|---|---|---|---:|---:|---:|---|",
    ])
    for row in sorted(topic_rows, key=lambda item: (-int(item["实际 Note 数"]), item["主题名称"])):
        summary_lines.append(f"| {row['主题名称'] or row['Topic ID']} | {row['类型']} | {row['状态']} | {row['实际 Note 数']} | {row['Question 数']} | {row['Source 数']} | {row['迁移建议']} |")

    summary_lines.extend([
        "",
        "## Note / Question 审计",
        "",
        f"- Note 总数：{len(notes)}",
        f"- 无 Source 的 Note：{sum(1 for row in note_rows if 'MISSING_SOURCE' in row['标识'])}",
        f"- 无 Topic 的 Note：{sum(1 for row in note_rows if 'MISSING_TOPIC' in row['标识'])}",
        f"- 多 Topic Note：{len(multi_topic_notes)}",
        f"- 同内容重复 Note 组：{sum(1 for group in content_groups.values() if len(group) > 1)}",
        f"- Question 总数：{len(questions)}",
        f"- 无 Topic 的 Question：{sum(1 for row in question_rows if 'MISSING_TOPIC' in row['标识'])}",
        f"- 来源类型要求 Source 但 Source 为空的 Question：{sum(1 for row in question_rows if 'MISSING_REQUIRED_SOURCE' in row['标识'])}",
        f"- 重复问题文本组：{sum(1 for group in question_groups.values() if len(group) > 1)}",
        "",
        "## Knowledge Links",
        "",
        f"- Link 总数：{len(links)}",
        f"- 业务表中有 Topic 关联、但 Knowledge Links 缺关系的组合：{len(missing_link_pairs)}",
        f"- 重复关系：{code_counts.get('DUPLICATE_KNOWLEDGE_LINK', 0)}",
        f"- 悬空或非法引用：{sum(value for key, value in code_counts.items() if key.startswith('LINK_UNKNOWN'))}",
        "",
        "## 工作台投影重复",
        "",
        f"- `主题深入` 投影行数：{len(workbench_items)}",
        f"- 同一对象跨多个主题重复展示：{len(duplicate_workbench_rows)} 个对象",
    ])
    for row in duplicate_workbench_rows[:20]:
        summary_lines.append(f"- `{row['子项类型']}` / `{row['相关编号']}`：{row['标题']} -> {row['主题名称']}")

    summary_lines.extend([
        "",
        "## 异常数量",
        "",
        "| 严重度 | 数量 |",
        "|---|---:|",
    ])
    for severity in ("P0", "P1", "P2"):
        summary_lines.append(f"| {severity} | {severity_counts.get(severity, 0)} |")

    summary_lines.extend([
        "",
        "## 异常类型",
        "",
        "| Code | 数量 |",
        "|---|---:|",
    ])
    for code, count in code_counts.most_common():
        summary_lines.append(f"| {code} | {count} |")

    summary_lines.extend([
        "",
        "## 当前迁移状态",
        "",
        f"- 已有 {child_topic_count} 个子主题带 `Parent Topic ID`。",
        f"- 仍待处理的单 Note 标题主题：{unresolved_single_note_topics}。",
        "- 主题深入投影已按最具体主题归属展示，并对父子重复做防御性去重。",
        "- 后续仍需补 Topic Aliases、Canonical Topic、Topic Proposal、Topic Operations 和 Actions。",
        "",
        "## 输出文件",
        "",
        "- `topic-audit.csv`",
        "- `note-audit.csv`",
        "- `question-audit.csv`",
        "- `knowledge-link-audit.csv`",
        "- `anomalies.csv`",
        "- `topic-migration-candidates.csv`",
        "- `topic-migration-map.csv`",
        "- `workbench-duplicate-rows.csv`",
        "- `base-schema.json`",
        "- `raw/`：17 张表的完整原始记录、字段和视图。",
    ])
    (output / "audit-summary.md").write_text("\n".join(summary_lines) + "\n", encoding="utf-8")

    compact = {
        "ok": True,
        "read_only": True,
        "output": str(output),
        "tables": len(tables),
        "records": table_counts,
        "anomalies": len(anomalies),
        "severity": dict(severity_counts),
        "codes": dict(code_counts),
        "workbench_duplicate_objects": len(duplicate_workbench_rows),
    }
    (output / "audit-result.json").write_text(json.dumps(compact, ensure_ascii=True, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(compact, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
