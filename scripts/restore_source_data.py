from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from phase0_agent.config import AgentAppConfig  # noqa: E402
from phase0_agent.feishu_cli import LarkCli  # noqa: E402

DEFAULT_CONFIG = ROOT / "config" / "local.json"
DEFAULT_BACKUP = ROOT / "test-results" / "2026-12-04-pre-reset-backup" / "raw"
DEFAULT_OUTPUT = ROOT / "test-results" / "2026-12-04-source-restore"


def text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return ", ".join(text(item) for item in value)
    if isinstance(value, dict):
        return str(value.get("text") or value.get("name") or value.get("value") or "")
    return str(value).strip()


def load_raw(backup: Path, pattern: str) -> dict[str, Any]:
    path = next(backup.glob(pattern))
    return json.loads(path.read_text(encoding="utf-8"))


def writable_fields(fields: list[dict[str, Any]], *, clear_relations: bool = False) -> list[str]:
    readonly = {"created_at", "updated_at", "created_by", "updated_by", "auto_number", "formula", "lookup"}
    names = [text(field.get("name")) for field in fields if text(field.get("type")) not in readonly]
    if clear_relations:
        names = [name for name in names if name not in {"Topic IDs", "Note IDs", "Question IDs", "Source IDs", "Card IDs"}]
    return names


def main() -> int:
    parser = argparse.ArgumentParser(description="Restore Inbox, Sources and Thoughts from the pre-reset backup without restoring Notes/Questions.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--backup", type=Path, default=DEFAULT_BACKUP)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    config = AgentAppConfig.from_file(args.config)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    cli = LarkCli()

    inbox_raw = load_raw(args.backup, "05-Inbox.json")
    sources_raw = load_raw(args.backup, "10-Sources.json")
    thoughts_raw = load_raw(args.backup, "11-Thoughts.json")

    inbox_fields = writable_fields(inbox_raw["fields"])
    source_fields = writable_fields(sources_raw["fields"], clear_relations=True)
    thought_fields = writable_fields(thoughts_raw["fields"], clear_relations=True)

    current_inbox = cli.list_records(base_token=config.base_token, table_id=config.tables.inbox, fields=[], limit=2000, as_identity="user")
    current_sources = cli.list_records(base_token=config.base_token, table_id=config.tables.sources, fields=[], limit=2000, as_identity="user")
    current_thoughts = cli.list_records(base_token=config.base_token, table_id=config.tables.thoughts, fields=[], limit=2000, as_identity="user")

    inbox_updates = {}
    for row in inbox_raw["records"]:
        record_id = text(row.get("record_id"))
        if record_id:
            inbox_updates[record_id] = {field: row.get(field) for field in inbox_fields if field in row}

    existing_source_ids = {text(row.get("Source ID")) for row in current_sources}
    source_creates = []
    for row in sources_raw["records"]:
        if text(row.get("Source ID")) in existing_source_ids:
            continue
        payload = {field: row.get(field) for field in source_fields if field in row}
        source_creates.append(payload)

    existing_thought_ids = {text(row.get("Thought ID")) for row in current_thoughts}
    thought_creates = []
    for row in thoughts_raw["records"]:
        if text(row.get("Thought ID")) in existing_thought_ids:
            continue
        payload = {field: row.get(field) for field in thought_fields if field in row}
        thought_creates.append(payload)

    plan = {
        "inbox_updates": len(inbox_updates),
        "source_creates": len(source_creates),
        "thought_creates": len(thought_creates),
        "not_restored": ["Notes", "Questions", "Topics", "Evidence", "Drafts", "Reviews", "Knowledge Links"],
    }
    if not args.apply:
        print(json.dumps({"ok": True, "apply": False, "plan": plan}, ensure_ascii=True, indent=2))
        return 0

    if inbox_updates:
        cli.batch_update(base_token=config.base_token, table_id=config.tables.inbox, updates=inbox_updates, as_identity="user")
    if source_creates:
        cli.create_records(base_token=config.base_token, table_id=config.tables.sources, records=source_creates, as_identity="user")
    if thought_creates:
        cli.create_records(base_token=config.base_token, table_id=config.tables.thoughts, records=thought_creates, as_identity="user")

    result = {"ok": True, "apply": True, **plan}
    (output / "restore-result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
