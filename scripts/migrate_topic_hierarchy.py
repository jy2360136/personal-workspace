from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from phase0_agent.agent_jobs import SHANGHAI, format_feishu_datetime, now_beijing  # noqa: E402
from phase0_agent.config import AgentAppConfig  # noqa: E402
from phase0_agent.feishu_cli import LarkCli  # noqa: E402
from phase0_agent.workbench_projection import WorkbenchProjectionService  # noqa: E402

DEFAULT_CONFIG = ROOT / "config" / "local.json"
DEFAULT_OUTPUT = ROOT / "test-results" / "2026-12-03-v2-topic-migration"
PARENT_TOPIC_ID = "topic-5e4c56576c77"
PARENT_TOPIC_NAME = "二次元游戏厂商竞争与长线运营"
CHILDREN = [
    ("第三方流水口径", "topic-6fc3c649da11", "bilibili-BV1tJyLzDExi_p1-N1"),
    ("存量竞争", "topic-6a67730439dc", "bilibili-BV1tJyLzDExi_p1-N2"),
    ("工业化内容生产", "topic-d8d06ff5e2c9", "bilibili-BV1tJyLzDExi_p1-N3"),
    ("多端互通与形态外溢", "topic-88a9ff7ec3fe", "bilibili-BV1tJyLzDExi_p1-N4"),
    ("IP厚度与社区生态", "topic-6cc6a63436cb", "bilibili-BV1tJyLzDExi_p1-N5"),
    ("长生命周期产品", "topic-ec902bc8ad58", "bilibili-BV1tJyLzDExi_p1-N6"),
]


def text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return ", ".join(part for item in value if (part := text(item)))
    if isinstance(value, dict):
        return str(value.get("text") or value.get("name") or value.get("value") or "")
    return str(value).strip()


def ids(value: Any) -> list[str]:
    raw = text(value)
    if not raw:
        return []
    return [part.strip() for part in raw.replace("，", ",").replace("；", ";").replace("\n", ",").split(",") if part.strip()]


def dump(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")


def table_rows(cli: LarkCli, config: AgentAppConfig, table: str) -> list[dict[str, Any]]:
    return cli.list_records(base_token=config.base_token, table_id=table, fields=[], limit=2000, as_identity="user")


def field_list(cli: LarkCli, config: AgentAppConfig, table: str) -> list[dict[str, Any]]:
    return cli.run_json(["base", "+field-list", "--base-token", config.base_token, "--table-id", table, "--as", "user", "--json"]).get("data", {}).get("fields", [])


def ensure_field(cli: LarkCli, config: AgentAppConfig, table: str, definition: dict[str, Any], actions: list[dict[str, Any]]) -> None:
    existing = {text(field.get("name")): field for field in field_list(cli, config, table)}
    name = text(definition.get("name"))
    if name in existing:
        actions.append({"table": table, "field": name, "action": "already_exists", "field_id": existing[name].get("id")})
        return
    result = cli.create_fields(base_token=config.base_token, table_id=table, fields=[definition], as_identity="user")
    actions.append({"table": table, "field": name, "action": "created", "result": result})
    print(f"created field: {table}.{name}", flush=True)


def snapshot(rows: list[dict[str, Any]], keys: list[str]) -> list[dict[str, Any]]:
    result = []
    for row in rows:
        record = {"record_id": row.get("record_id")}
        for key in keys:
            record[key] = row.get(key)
        result.append(record)
    return result
def run_apply(config: AgentAppConfig, output: Path) -> dict[str, Any]:
    output.mkdir(parents=True, exist_ok=True)
    cli = LarkCli()
    actions: list[dict[str, Any]] = []
    now = format_feishu_datetime(now_beijing())

    topics = table_rows(cli, config, config.tables.topics)
    notes = table_rows(cli, config, config.tables.notes)
    links = table_rows(cli, config, config.tables.knowledge_links)
    topic_by_id = {text(row.get("Topic ID")): row for row in topics}
    note_by_id = {text(row.get("Note ID")): row for row in notes}

    parent = topic_by_id.get(PARENT_TOPIC_ID)
    if not parent or text(parent.get("主题名称")) != PARENT_TOPIC_NAME:
        raise RuntimeError("Expected aggregate topic is missing or renamed")

    preflight = []
    for child_name, child_id, note_id in CHILDREN:
        child = topic_by_id.get(child_id)
        note = note_by_id.get(note_id)
        if not child or text(child.get("主题名称")) != child_name:
            raise RuntimeError(f"Expected child topic missing/renamed: {child_name} / {child_id}")
        if not note:
            raise RuntimeError(f"Expected note missing: {note_id}")
        note_topics = set(ids(note.get("Topic IDs")))
        if child_id not in note_topics or PARENT_TOPIC_ID not in note_topics:
            raise RuntimeError(f"Unexpected note-topic membership for {note_id}: {sorted(note_topics)}")
        preflight.append({"child_id": child_id, "child_name": child_name, "note_id": note_id, "note_text": text(note.get("标题"))})

    backup = {
        "created_at": datetime.now(SHANGHAI).isoformat(),
        "topics": snapshot(topics, ["Topic ID", "主题名称", "Parent Topic ID", "Note IDs", "Updated At"]),
        "notes": snapshot(notes, ["Note ID", "标题", "Topic IDs", "Updated At"]),
        "knowledge_links": links,
        "workbench_topics": table_rows(cli, config, config.tables.workbench_topics),
        "workbench_topic_items": table_rows(cli, config, config.tables.workbench_topic_items),
    }
    backup_path = output / "backup.json"
    if backup_path.exists():
        backup_path = output / f"backup-{datetime.now(SHANGHAI).strftime('%Y%m%dT%H%M%S')}.json"
    dump(backup_path, backup)
    dump(output / "preflight.json", {"ok": True, "parent_topic_id": PARENT_TOPIC_ID, "children": preflight, "backup_path": str(backup_path)})

    ensure_field(cli, config, config.tables.topics, {"name": "Parent Topic ID", "type": "text"}, actions)
    ensure_field(cli, config, config.tables.workbench_topics, {"name": "父主题", "type": "text"}, actions)
    ensure_field(cli, config, config.tables.workbench_topics, {"name": "层级", "type": "number"}, actions)
    ensure_field(cli, config, config.tables.workbench_topics, {"name": "子主题数", "type": "number"}, actions)
    ensure_field(cli, config, config.tables.workbench_topics, {"name": "直接笔记数", "type": "number"}, actions)
    ensure_field(cli, config, config.tables.workbench_topic_items, {"name": "父主题", "type": "text"}, actions)
    ensure_field(cli, config, config.tables.workbench_topic_items, {"name": "层级", "type": "number"}, actions)

    topic_updates: dict[str, dict[str, Any]] = {}
    note_updates: dict[str, dict[str, Any]] = {}
    for _, child_id, note_id in CHILDREN:
        child_record_id = text(topic_by_id[child_id].get("record_id"))
        if text(topic_by_id[child_id].get("Parent Topic ID")) != PARENT_TOPIC_ID:
            topic_updates[child_record_id] = {"Parent Topic ID": PARENT_TOPIC_ID, "Updated At": now}
        note = note_by_id[note_id]
        current_topics = ids(note.get("Topic IDs"))
        remaining = [item for item in current_topics if item != PARENT_TOPIC_ID]
        if child_id not in remaining:
            remaining.append(child_id)
        desired = ", ".join(dict.fromkeys(remaining))
        if desired != text(note.get("Topic IDs")):
            note_updates[text(note.get("record_id"))] = {"Topic IDs": desired, "Updated At": now}

    child_note_ids = {note_id for _, _, note_id in CHILDREN}
    parent_notes = [item for item in ids(parent.get("Note IDs")) if item not in child_note_ids]
    parent_record_id = text(parent.get("record_id"))
    if parent_notes:
        parent_update = {"Note IDs": ", ".join(parent_notes), "Updated At": now}
    else:
        parent_update = {"Note IDs": "", "Updated At": now}
    if text(parent.get("Note IDs")) != text(parent_update["Note IDs"]):
        topic_updates[parent_record_id] = parent_update

    if topic_updates:
        cli.batch_update(base_token=config.base_token, table_id=config.tables.topics, updates=topic_updates, as_identity="user")
        actions.append({"table": config.tables.topics, "action": "batch_update", "count": len(topic_updates), "record_ids": sorted(topic_updates)})
    if note_updates:
        cli.batch_update(base_token=config.base_token, table_id=config.tables.notes, updates=note_updates, as_identity="user")
        actions.append({"table": config.tables.notes, "action": "batch_update", "count": len(note_updates), "record_ids": sorted(note_updates)})
    parent_note_links = []
    existing_hierarchy = {text(row.get("Link ID")): row for row in links}
    for row in links:
        if (
            text(row.get("From Type")).lower() == "note"
            and text(row.get("From ID")) in child_note_ids
            and text(row.get("To Type")).lower() == "topic"
            and text(row.get("To ID")) == PARENT_TOPIC_ID
        ):
            parent_note_links.append(row)
    if parent_note_links:
        args = ["base", "+record-delete", "--base-token", config.base_token, "--table-id", config.tables.knowledge_links, "--as", "user", "--yes"]
        for row in parent_note_links:
            args.extend(["--record-id", text(row.get("record_id"))])
        cli.run_json(args)
        actions.append({"table": config.tables.knowledge_links, "action": "delete_parent_note_links", "count": len(parent_note_links), "record_ids": [text(row.get("record_id")) for row in parent_note_links]})

    hierarchy_records = []
    for _, child_id, _ in CHILDREN:
        link_id = f"link-v2-hierarchy-{child_id}"
        if link_id in existing_hierarchy:
            continue
        hierarchy_records.append({
            "Link ID": link_id,
            "From Type": "topic",
            "From ID": child_id,
            "Relation": "child_of",
            "To Type": "topic",
            "To ID": PARENT_TOPIC_ID,
            "Confidence": 1.0,
        })
    if hierarchy_records:
        created = cli.create_records(base_token=config.base_token, table_id=config.tables.knowledge_links, records=hierarchy_records, as_identity="user")
        actions.append({"table": config.tables.knowledge_links, "action": "create_hierarchy_links", "count": len(hierarchy_records), "record_ids": created})

    service = WorkbenchProjectionService(config, cli=cli)
    projection_counts = {
        "主题工作台": service.rebuild_topics(),
        "主题深入": service.rebuild_topic_items(),
    }
    actions.append({"table": "projection", "action": "rebuild", "counts": projection_counts})

    # Make hierarchy visible in the existing native views.
    view_specs = [
        (config.tables.workbench_topics, ["主题名称", "父主题", "层级", "子主题数", "类型", "状态", "下一步", "描述", "笔记数", "直接笔记数", "问题数", "证据数", "稿件数", "更新时间"]),
        (config.tables.workbench_topic_items, ["父主题", "主题名称", "层级", "主题类型", "主题状态", "下一步", "子项类型", "标题", "摘要", "状态", "来源", "更新时间"]),
    ]
    for table, visible in view_specs:
        views = cli.run_json(["base", "+view-list", "--base-token", config.base_token, "--table-id", table, "--as", "user", "--json"]).get("data", {}).get("views", [])
        for view in views:
            if text(view.get("type")) == "grid":
                cli.run_json([
                    "base", "+view-set-visible-fields", "--base-token", config.base_token,
                    "--table-id", table, "--view-id", text(view.get("id")), "--as", "user",
                    "--json", json.dumps({"visible_fields": visible}, ensure_ascii=False),
                ])
                actions.append({"table": table, "view": text(view.get("name")), "action": "set_visible_fields"})

    fresh_topics = table_rows(cli, config, config.tables.topics)
    fresh_notes = table_rows(cli, config, config.tables.notes)
    fresh_links = table_rows(cli, config, config.tables.knowledge_links)
    fresh_workbench_topics = table_rows(cli, config, config.tables.workbench_topics)
    fresh_topic_items = table_rows(cli, config, config.tables.workbench_topic_items)
    fresh_topic_by_id = {text(row.get("Topic ID")): row for row in fresh_topics}
    fresh_note_by_id = {text(row.get("Note ID")): row for row in fresh_notes}

    hierarchy_ok = all(text(fresh_topic_by_id[child_id].get("Parent Topic ID")) == PARENT_TOPIC_ID for _, child_id, _ in CHILDREN)
    notes_ok = all(ids(fresh_note_by_id[note_id].get("Topic IDs")) == [child_id] for _, child_id, note_id in CHILDREN)
    parent_note_ok = not (set(ids(fresh_topic_by_id[PARENT_TOPIC_ID].get("Note IDs"))) & child_note_ids)
    hierarchy_link_rows = [row for row in fresh_links if text(row.get("Relation")) == "child_of" and text(row.get("From ID")) in {child_id for _, child_id, _ in CHILDREN} and text(row.get("To ID")) == PARENT_TOPIC_ID]
    old_parent_links = [row for row in fresh_links if text(row.get("From Type")).lower() == "note" and text(row.get("From ID")) in child_note_ids and text(row.get("To Type")).lower() == "topic" and text(row.get("To ID")) == PARENT_TOPIC_ID]

    parent_by = {text(row.get("Topic ID")): text(row.get("Parent Topic ID")) for row in fresh_topics}
    grouped = {}
    for row in fresh_topic_items:
        key = (text(row.get("子项类型")), text(row.get("相关编号")))
        grouped.setdefault(key, set()).add(text(row.get("Topic ID")))
    duplicate_ancestor_pairs = []
    for key, topic_ids in grouped.items():
        topic_ids = list(topic_ids)
        for left in topic_ids:
            current = parent_by.get(left, "")
            while current:
                if current in topic_ids:
                    duplicate_ancestor_pairs.append({"item_type": key[0], "item_id": key[1], "topic": left, "ancestor": current})
                current = parent_by.get(current, "")

    workbench_parent = next((row for row in fresh_workbench_topics if text(row.get("Topic ID")) == PARENT_TOPIC_ID), {})
    verification = {
        "ok": hierarchy_ok and notes_ok and parent_note_ok and len(hierarchy_link_rows) == len(CHILDREN) and not old_parent_links and not duplicate_ancestor_pairs,
        "hierarchy_ok": hierarchy_ok,
        "notes_ok": notes_ok,
        "parent_has_no_redundant_child_notes": parent_note_ok,
        "hierarchy_links": len(hierarchy_link_rows),
        "old_parent_note_links": len(old_parent_links),
        "duplicate_ancestor_pairs": duplicate_ancestor_pairs,
        "workbench_topic_items_before": len(backup["workbench_topic_items"]),
        "workbench_topic_items_after": len(fresh_topic_items),
        "parent_workbench_note_count": workbench_parent.get("笔记数"),
        "parent_workbench_child_count": workbench_parent.get("子主题数"),
        "parent_workbench_direct_note_count": workbench_parent.get("直接笔记数"),
    }
    dump(output / "verification.json", verification)
    result = {"ok": bool(verification["ok"]), "actions": actions, "projection_counts": projection_counts, "verification": verification}
    dump(output / "migration-result.json", result)
    (output / "migration-summary.md").write_text(
        "# Topic 父子层级迁移结果\n\n"
        f"- 执行时间：{datetime.now(SHANGHAI).isoformat()}\n"
        f"- 父主题：{PARENT_TOPIC_NAME} (`{PARENT_TOPIC_ID}`)\n"
        f"- 子主题数：{len(CHILDREN)}\n"
        f"- 删除多余 Note→父主题链接：{len(parent_note_links)}\n"
        f"- 新建 Topic child_of 链接：{len(hierarchy_records)}\n"
        f"- 主题深入投影行数：{len(backup['workbench_topic_items'])} → {len(fresh_topic_items)}\n"
        f"- 父子重复对数：{len(duplicate_ancestor_pairs)}\n"
        f"- 验证结果：{'通过' if verification['ok'] else '失败'}\n",
        encoding="utf-8",
    )
    return result
def run_dry(config: AgentAppConfig, output: Path) -> dict[str, Any]:
    output.mkdir(parents=True, exist_ok=True)
    cli = LarkCli()
    topics = table_rows(cli, config, config.tables.topics)
    notes = table_rows(cli, config, config.tables.notes)
    links = table_rows(cli, config, config.tables.knowledge_links)
    topic_by_id = {text(row.get("Topic ID")): row for row in topics}
    note_by_id = {text(row.get("Note ID")): row for row in notes}
    planned = []
    for child_name, child_id, note_id in CHILDREN:
        child = topic_by_id.get(child_id)
        note = note_by_id.get(note_id)
        if not child or text(child.get("主题名称")) != child_name:
            raise RuntimeError(f"Expected child topic missing/renamed: {child_name} / {child_id}")
        if not note:
            raise RuntimeError(f"Expected note missing: {note_id}")
        current_topics = ids(note.get("Topic IDs"))
        remaining = [item for item in current_topics if item != PARENT_TOPIC_ID]
        if child_id not in remaining:
            remaining.append(child_id)
        desired_topics = list(dict.fromkeys(remaining))
        planned.append({
            "topic_id": child_id,
            "topic_name": child_name,
            "parent_topic_id": PARENT_TOPIC_ID,
            "current_parent_topic_id": text(child.get("Parent Topic ID")),
            "topic_update_needed": text(child.get("Parent Topic ID")) != PARENT_TOPIC_ID,
            "note_id": note_id,
            "note_title": text(note.get("标题")),
            "current_note_topics": current_topics,
            "desired_note_topics": desired_topics,
            "note_update_needed": desired_topics != current_topics,
        })
    existing_fields = {
        "Topics": {text(field.get("name")) for field in field_list(cli, config, config.tables.topics)},
        "主题工作台": {text(field.get("name")) for field in field_list(cli, config, config.tables.workbench_topics)},
        "主题深入": {text(field.get("name")) for field in field_list(cli, config, config.tables.workbench_topic_items)},
    }
    required = {
        "Topics": {"Parent Topic ID"},
        "主题工作台": {"父主题", "层级", "子主题数", "直接笔记数"},
        "主题深入": {"父主题", "层级"},
    }
    parent_note_links = [row for row in links if text(row.get("From Type")).lower() == "note" and text(row.get("From ID")) in {note_id for _, _, note_id in CHILDREN} and text(row.get("To Type")).lower() == "topic" and text(row.get("To ID")) == PARENT_TOPIC_ID]
    missing_fields = {table: sorted(required[table] - existing_fields[table]) for table in required}
    existing_link_ids = {text(row.get("Link ID")) for row in links}
    pending_hierarchy_links = [f"link-v2-hierarchy-{child_id}" for _, child_id, _ in CHILDREN if f"link-v2-hierarchy-{child_id}" not in existing_link_ids]
    result = {
        "ok": True,
        "apply": False,
        "parent_topic": {"id": PARENT_TOPIC_ID, "name": PARENT_TOPIC_NAME},
        "children": planned,
        "missing_fields": missing_fields,
        "delete_parent_note_links": [text(row.get("record_id")) for row in parent_note_links],
        "create_hierarchy_links": pending_hierarchy_links,
        "changes_pending": sum(1 for item in planned if item["topic_update_needed"] or item["note_update_needed"]) + len(parent_note_links) + len(pending_hierarchy_links) + sum(len(value) for value in missing_fields.values()),
    }
    dump(output / "dry-run.json", result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Migrate the reviewed six Note-title Topics into one parent-child Topic hierarchy")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--apply", action="store_true", help="Execute the migration. Without this flag, only print the plan.")
    parser.add_argument("--rollback", type=Path, default=None, help="Restore data from a migration backup JSON.")
    args = parser.parse_args()
    config = AgentAppConfig.from_file(args.config)
    output = args.output.resolve()
    if args.rollback:
        result = run_rollback(config, args.rollback.resolve(), output)
    else:
        result = run_apply(config, output) if args.apply else run_dry(config, output)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
def run_rollback(config: AgentAppConfig, backup_path: Path, output: Path) -> dict[str, Any]:
    backup = json.loads(backup_path.read_text(encoding="utf-8"))
    cli = LarkCli()
    actions: list[dict[str, Any]] = []

    topic_updates = {}
    for row in backup.get("topics", []):
        values = {key: row.get(key) for key in ("Parent Topic ID", "Note IDs", "Updated At")}
        topic_updates[text(row.get("record_id"))] = values
    if topic_updates:
        cli.batch_update(base_token=config.base_token, table_id=config.tables.topics, updates=topic_updates, as_identity="user")
        actions.append({"table": config.tables.topics, "action": "restore", "count": len(topic_updates)})

    note_updates = {}
    for row in backup.get("notes", []):
        values = {key: row.get(key) for key in ("Topic IDs", "Updated At")}
        note_updates[text(row.get("record_id"))] = values
    if note_updates:
        cli.batch_update(base_token=config.base_token, table_id=config.tables.notes, updates=note_updates, as_identity="user")
        actions.append({"table": config.tables.notes, "action": "restore", "count": len(note_updates)})

    current_links = table_rows(cli, config, config.tables.knowledge_links)
    generated_links = [row for row in current_links if text(row.get("Link ID")).startswith("link-v2-hierarchy-")]
    if generated_links:
        args = ["base", "+record-delete", "--base-token", config.base_token, "--table-id", config.tables.knowledge_links, "--as", "user", "--yes"]
        for row in generated_links:
            args.extend(["--record-id", text(row.get("record_id"))])
        cli.run_json(args)
        actions.append({"table": config.tables.knowledge_links, "action": "delete_generated_hierarchy_links", "count": len(generated_links)})

    current_ids = {text(row.get("Link ID")) for row in current_links}
    missing_links = []
    for row in backup.get("knowledge_links", []):
        if text(row.get("Link ID")) in current_ids:
            continue
        restored = {key: value for key, value in row.items() if key not in {"record_id", "Created At"}}
        if text(restored.get("Link ID")):
            missing_links.append(restored)
    if missing_links:
        created = cli.create_records(base_token=config.base_token, table_id=config.tables.knowledge_links, records=missing_links, as_identity="user")
        actions.append({"table": config.tables.knowledge_links, "action": "restore_missing_links", "count": len(missing_links), "record_ids": created})

    service = WorkbenchProjectionService(config, cli=cli)
    counts = {"主题工作台": service.rebuild_topics(), "主题深入": service.rebuild_topic_items()}
    actions.append({"table": "projection", "action": "rebuild", "counts": counts})
    result = {"ok": True, "rollback_from": str(backup_path), "actions": actions, "projection_counts": counts}
    output.mkdir(parents=True, exist_ok=True)
    dump(output / "rollback-result.json", result)
    return result
