from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from phase0_agent.agent_jobs import SHANGHAI  # noqa: E402
from phase0_agent.config import AgentAppConfig  # noqa: E402
from phase0_agent.feishu_cli import LarkCli  # noqa: E402

DEFAULT_CONFIG = ROOT / "config" / "local.json"
DEFAULT_OUTPUT = ROOT / "test-results" / "2026-12-04-knowledge-card-reset"


def text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return ", ".join(text(item) for item in value)
    if isinstance(value, dict):
        return str(value.get("text") or value.get("name") or value.get("value") or "")
    return str(value).strip()


def delete_all(cli: LarkCli, config: AgentAppConfig, table: str) -> dict[str, Any]:
    rows = cli.list_records(base_token=config.base_token, table_id=table, fields=[], limit=2000, as_identity="user")
    record_ids = [text(row.get("record_id")) for row in rows if text(row.get("record_id"))]
    deleted = 0
    for start in range(0, len(record_ids), 100):
        chunk = record_ids[start:start + 100]
        args = ["base", "+record-delete", "--base-token", config.base_token, "--table-id", table, "--as", "user", "--yes"]
        for record_id in chunk:
            args.extend(["--record-id", record_id])
        cli.run_json(args)
        deleted += len(chunk)
    return {"table": table, "before": len(rows), "deleted": deleted}


def scrub_inbox(cli: LarkCli, config: AgentAppConfig) -> dict[str, Any]:
    rows = cli.list_records(base_token=config.base_token, table_id=config.tables.inbox, fields=[], limit=2000, as_identity="user")
    updates = {
        text(row.get("record_id")): {"标题": "", "状态": "待处理", "处理结果": "", "Thought ID": ""}
        for row in rows
        if text(row.get("record_id"))
    }
    if updates:
        cli.batch_update(base_token=config.base_token, table_id=config.tables.inbox, updates=updates, as_identity="user")
    return {"table": config.tables.inbox, "records_scrubbed": len(updates)}


def move_to_system(cli: LarkCli, config: AgentAppConfig, table: str) -> dict[str, Any] | None:
    blocks = cli.run_json(["base", "+base-block-list", "--base-token", config.base_token, "--as", "user", "--json"]).get("data", {}).get("blocks", [])
    tables = cli.run_json(["base", "+table-list", "--base-token", config.base_token, "--as", "user", "--json"]).get("data", {}).get("tables", [])
    table_id = next((text(item.get("id")) for item in tables if text(item.get("name")) == table), "")
    folder = next((item for item in blocks if item.get("type") == "folder" and text(item.get("name")) == "99 系统数据（勿动）"), None)
    block = next((item for item in blocks if item.get("type") == "table" and text(item.get("id")) == table_id), None)
    if not table_id or not folder:
        return None
    if block and text(block.get("parent_id")) == text(folder.get("id")):
        return {"table": table, "moved": False, "reason": "already_in_system"}
    result = cli.run_json(["base", "+base-block-move", "--base-token", config.base_token, "--block-id", table_id, "--parent-id", text(folder.get("id")), "--as", "user"])
    return {"table": table, "moved": True, "result": result}


def main() -> int:
    parser = argparse.ArgumentParser(description="Back up and clear AI-generated knowledge while preserving raw Inbox inputs.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--backup", type=Path, default=ROOT / "test-results" / "2026-12-04-pre-reset-backup" / "base-schema.json")
    args = parser.parse_args()
    config = AgentAppConfig.from_file(args.config)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if not args.backup.exists():
        raise RuntimeError(f"Pre-reset backup not found: {args.backup}")

    tables = [
        config.tables.notes,
        config.tables.questions,
        config.tables.topics,
        config.tables.evidence,
        config.tables.drafts,
        config.tables.reviews,
        config.tables.knowledge_links,
        config.tables.workbench_inbox,
        config.tables.keyword_stats,
        config.tables.workbench_topics,
        config.tables.workbench_topic_items,
        config.tables.workbench_drafts,
    ]
    cli = LarkCli()
    plan = []
    for table in tables:
        rows = cli.list_records(base_token=config.base_token, table_id=table, fields=[], limit=2000, as_identity="user")
        plan.append({"table": table, "delete_records": len(rows)})
    if not args.apply:
        result = {"ok": True, "apply": False, "backup": str(args.backup), "plan": plan}
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return 0

    results = [delete_all(cli, config, table) for table in tables]
    inbox_scrub = None
    moves = [move for table in [config.tables.workbench_inbox, config.tables.keyword_stats] if (move := move_to_system(cli, config, table))]
    result = {
        "ok": True,
        "apply": True,
        "executed_at": datetime.now(SHANGHAI).isoformat(),
        "backup": str(args.backup),
        "preserved_tables": [config.tables.inbox, config.tables.sources, config.tables.thoughts, config.tables.jobs, config.tables.devices, config.tables.knowledge_cards],
        "cleared_tables": results,
        "inbox_scrub": inbox_scrub,
        "moved_tables": moves,
    }
    (output / "reset-result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
