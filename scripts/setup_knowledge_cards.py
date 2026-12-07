from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from phase0_agent.config import AgentAppConfig  # noqa: E402
from phase0_agent.feishu_cli import LarkCli  # noqa: E402

DEFAULT_CONFIG = ROOT / "config" / "local.json"
TABLE_NAME = "知识卡片"


def text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return ", ".join(text(item) for item in value)
    if isinstance(value, dict):
        return str(value.get("text") or value.get("name") or value.get("value") or "")
    return str(value).strip()


def field_defs() -> list[dict[str, Any]]:
    return [
        {"name": "Card ID", "type": "text"},
        {"name": "来源标题", "type": "text"},
        {"name": "来源类型", "type": "select", "multiple": False, "options": [{"name": x} for x in ["灵感", "视频", "文章"]]},
        {"name": "来源链接", "type": "text", "style": {"type": "url"}},
        {"name": "Source ID", "type": "text"},
        {"name": "Inbox ID", "type": "text"},
        {"name": "Job ID", "type": "text"},
        {"name": "卡片类型", "type": "select", "multiple": False, "options": [{"name": x} for x in ["要点", "问题"]]},
        {"name": "标题", "type": "text"},
        {"name": "AI 答案", "type": "text"},
        {"name": "原文摘录", "type": "text"},
        {"name": "来源定位", "type": "text"},
        {"name": "问题来源", "type": "select", "multiple": False, "options": [{"name": x} for x in ["视频原文", "文章原文", "AI延伸", "不适用"]]},
        {"name": "答案依据", "type": "select", "multiple": False, "options": [{"name": x} for x in ["原文", "归纳", "AI推测", "无结论"]]},
        {"name": "优先级", "type": "select", "multiple": False, "options": [{"name": x} for x in ["P0", "P1", "P2", "P3"]]},
        {"name": "审核状态", "type": "select", "multiple": False, "options": [{"name": x} for x in ["待审核", "已采纳", "已拒绝"]]},
        {"name": "成题状态", "type": "select", "multiple": False, "options": [{"name": x} for x in ["未成题", "待确认主题", "已关联主题", "已忽略"]]},
        {"name": "Topic ID", "type": "text"},
        {"name": "标签", "type": "text"},
        {"name": "Created At", "type": "datetime"},
        {"name": "Updated At", "type": "datetime"},
        {"name": "采纳", "type": "button", "button_config": {"title": "采纳"}},
        {"name": "拒绝", "type": "button", "button_config": {"title": "拒绝"}},
    ]


def table_map(cli: LarkCli, config: AgentAppConfig) -> dict[str, dict[str, Any]]:
    return {text(row.get("name")): row for row in cli.run_json(["base", "+table-list", "--base-token", config.base_token, "--as", "user", "--json"]).get("data", {}).get("tables", [])}


def field_map(cli: LarkCli, config: AgentAppConfig, table_id: str) -> dict[str, dict[str, Any]]:
    return {text(row.get("name")): row for row in cli.run_json(["base", "+field-list", "--base-token", config.base_token, "--table-id", table_id, "--as", "user", "--json"]).get("data", {}).get("fields", [])}


def ensure_table(cli: LarkCli, config: AgentAppConfig, actions: list[dict[str, Any]]) -> str:
    tables = table_map(cli, config)
    if TABLE_NAME in tables:
        return text(tables[TABLE_NAME]["id"])
    result = cli.create_table(base_token=config.base_token, name=TABLE_NAME, fields=field_defs())
    tables = table_map(cli, config)
    if TABLE_NAME not in tables:
        raise RuntimeError(f"创建 {TABLE_NAME} 后未找到表: {result}")
    actions.append({"action": "create_table", "table": TABLE_NAME, "result": result})
    time.sleep(1)
    return text(tables[TABLE_NAME]["id"])


def ensure_fields(cli: LarkCli, config: AgentAppConfig, table_id: str, actions: list[dict[str, Any]], definitions: list[dict[str, Any]] | None = None) -> dict[str, dict[str, Any]]:
    existing = field_map(cli, config, table_id)
    source_defs = definitions or field_defs()
    missing = [item for item in source_defs if text(item.get("name")) not in existing]
    if missing:
        result = cli.create_fields(base_token=config.base_token, table_id=table_id, fields=missing, as_identity="user")
        actions.append({"action": "create_fields", "count": len(missing), "names": [text(item.get("name")) for item in missing], "result": result})
        time.sleep(1)
    return field_map(cli, config, table_id)
def ensure_view(cli: LarkCli, config: AgentAppConfig, table_id: str, name: str, *, filter_config: dict[str, Any] | None, group: str | None, visible: list[str], actions: list[dict[str, Any]]) -> None:
    views = {text(row.get("name")): row for row in cli.run_json(["base", "+view-list", "--base-token", config.base_token, "--table-id", table_id, "--as", "user", "--json"]).get("data", {}).get("views", [])}
    if name in views:
        view_id = text(views[name]["id"])
    else:
        result = cli.create_view(base_token=config.base_token, table_id=table_id, name=name, view_type="grid", as_identity="user")
        time.sleep(1)
        views = {text(row.get("name")): row for row in cli.run_json(["base", "+view-list", "--base-token", config.base_token, "--table-id", table_id, "--as", "user", "--json"]).get("data", {}).get("views", [])}
        view_id = text(views.get(name, {}).get("id")) or text(result.get("data", {}).get("view", {}).get("id"))
        actions.append({"action": "create_view", "view": name, "result": result})
    if not view_id:
        raise RuntimeError(f"无法创建视图: {name}")
    cli.run_json(["base", "+view-set-visible-fields", "--base-token", config.base_token, "--table-id", table_id, "--view-id", view_id, "--as", "user", "--json", json.dumps({"visible_fields": visible}, ensure_ascii=False)])
    if filter_config is not None:
        cli.run_json(["base", "+view-set-filter", "--base-token", config.base_token, "--table-id", table_id, "--view-id", view_id, "--as", "user", "--json", json.dumps(filter_config, ensure_ascii=False)])
    if group:
        cli.run_json(["base", "+view-set-group", "--base-token", config.base_token, "--table-id", table_id, "--view-id", view_id, "--as", "user", "--json", json.dumps({"group_config": [{"field": group, "desc": False}]}, ensure_ascii=False)])
    actions.append({"action": "configure_view", "view": name, "view_id": view_id})


def ensure_workflow(cli: LarkCli, config: AgentAppConfig, *, title: str, status: str, actions: list[dict[str, Any]]) -> str:
    data = cli.run_json(["base", "+workflow-list", "--base-token", config.base_token, "--as", "user", "--json"]).get("data", {})
    workflows = data.get("workflows") or data.get("items") or []
    existing = next((item for item in workflows if text(item.get("title")) == title), None)
    if existing:
        workflow_id = text(existing.get("workflow_id"))
    else:
        payload = {
            "client_token": uuid.uuid4().hex,
            "title": title,
            "steps": [
                {"id": "trigger", "type": "ButtonTrigger", "title": f"点击{status}按钮", "next": "set_status", "data": {"button_type": "buttonField", "table_name": TABLE_NAME}},
                {"id": "set_status", "type": "SetRecordAction", "title": f"设置审核状态为{status}", "next": None, "data": {"table_name": TABLE_NAME, "ref_info": {"step_id": "trigger"}, "field_values": [{"field_name": "审核状态", "value": [{"value_type": "option", "value": {"name": status}}]}]}},
            ],
        }
        path = cli._write_temp_json("knowledge-card-workflow", payload)  # reuse tested temp-file helper
        try:
            result = cli.run_json(["base", "+workflow-create", "--base-token", config.base_token, "--json", f"@{path}", "--as", "user"])
        finally:
            path.unlink(missing_ok=True)
        time.sleep(1)
        data = cli.run_json(["base", "+workflow-list", "--base-token", config.base_token, "--as", "user", "--json"]).get("data", {})
        created = next((item for item in (data.get("workflows") or data.get("items") or []) if text(item.get("title")) == title), {})
        workflow_id = text(created.get("workflow_id") or created.get("id"))
        actions.append({"action": "create_workflow", "title": title, "workflow_id": workflow_id, "result": result})
    if not workflow_id:
        raise RuntimeError(f"Workflow 创建后未返回 ID: {title}")
    cli.run_json(["base", "+workflow-enable", "--base-token", config.base_token, "--workflow-id", workflow_id, "--as", "user"])
    actions.append({"action": "enable_workflow", "title": title, "workflow_id": workflow_id})
    return workflow_id


def bind_button(cli: LarkCli, config: AgentAppConfig, table_id: str, fields: dict[str, dict[str, Any]], button: str, workflow_id: str, actions: list[dict[str, Any]]) -> None:
    field_id = text(fields[button].get("id"))
    existing = cli.run_json(["base", "+button-rule-get", "--base-token", config.base_token, "--table-id", table_id, "--field-id", field_id, "--as", "user", "--json"])
    target = existing.get("data", {}).get("target") or {}
    if text(target.get("id")) == workflow_id:
        actions.append({"action": "button_already_bound", "button": button, "workflow_id": workflow_id})
        return
    result = cli.run_json(["base", "+button-rule-bind", "--base-token", config.base_token, "--table-id", table_id, "--field-id", field_id, "--workflow-id", workflow_id, "--as", "user", "--json"])
    actions.append({"action": "bind_button", "button": button, "field_id": field_id, "workflow_id": workflow_id, "result": result})
def move_to_collection_folder(cli: LarkCli, config: AgentAppConfig, table_id: str, actions: list[dict[str, Any]]) -> None:
    blocks = cli.run_json(["base", "+base-block-list", "--base-token", config.base_token, "--as", "user", "--json"]).get("data", {}).get("blocks", [])
    folder = next((item for item in blocks if item.get("type") == "folder" and text(item.get("name")) == "01 收集箱"), None)
    table_block = next((item for item in blocks if item.get("type") == "table" and text(item.get("id")) == table_id), None)
    if not folder:
        raise RuntimeError("未找到 01 收集箱 文件夹")
    parent_id = text(table_block.get("parent_id")) if table_block else ""
    if parent_id != text(folder.get("id")):
        result = cli.run_json(["base", "+base-block-move", "--base-token", config.base_token, "--block-id", table_id, "--parent-id", text(folder.get("id")), "--as", "user"])
        actions.append({"action": "move_table", "table": TABLE_NAME, "folder": "01 收集箱", "result": result})


def main() -> int:
    parser = argparse.ArgumentParser(description="Create the review-first knowledge card table, views, buttons and workflows.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = parser.parse_args()
    config = AgentAppConfig.from_file(args.config)
    cli = LarkCli()
    actions: list[dict[str, Any]] = []
    table_id = ensure_table(cli, config, actions)
    fields = ensure_fields(cli, config, table_id, actions)
    ensure_fields(
        cli,
        config,
        config.tables.sources,
        actions,
        definitions=[{"name": "Card IDs", "type": "text"}, {"name": "Inbox ID", "type": "text"}],
    )
    visible = ["来源类型", "卡片类型", "标题", "AI 答案", "审核状态", "采纳", "拒绝", "成题状态", "原文摘录", "来源定位", "答案依据", "来源标题", "Updated At"]
    ensure_view(cli, config, table_id, "待审核", filter_config={"logic": "and", "conditions": [["审核状态", "intersects", ["待审核"]]]}, group="来源标题", visible=visible, actions=actions)
    ensure_view(cli, config, table_id, "已采纳", filter_config={"logic": "and", "conditions": [["审核状态", "intersects", ["已采纳"]]]}, group="来源标题", visible=visible, actions=actions)
    ensure_view(cli, config, table_id, "有效卡片", filter_config={"logic": "and", "conditions": [["审核状态", "intersects", ["待审核", "已采纳"]]]}, group=None, visible=visible, actions=actions)
    all_views = {text(row.get("name")): row for row in cli.run_json(["base", "+view-list", "--base-token", config.base_token, "--table-id", table_id, "--as", "user", "--json"]).get("data", {}).get("views", [])}
    default_view = all_views.get("表格")
    if default_view:
        cli.run_json(["base", "+view-delete", "--base-token", config.base_token, "--table-id", table_id, "--view-id", text(default_view.get("id")), "--as", "user", "--yes"])
        actions.append({"action": "delete_default_view", "view": "表格"})

    accept_workflow = ensure_workflow(cli, config, title="知识卡片-采纳", status="已采纳", actions=actions)
    reject_workflow = ensure_workflow(cli, config, title="知识卡片-拒绝", status="已拒绝", actions=actions)
    bind_button(cli, config, table_id, fields, "采纳", accept_workflow, actions)
    bind_button(cli, config, table_id, fields, "拒绝", reject_workflow, actions)
    move_to_collection_folder(cli, config, table_id, actions)
    result = {"ok": True, "table": TABLE_NAME, "table_id": table_id, "actions": actions}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
