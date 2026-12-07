from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from phase0_agent.config import AgentAppConfig  # noqa: E402
from phase0_agent.feishu_cli import FeishuCliError, LarkCli  # noqa: E402


def text(name: str) -> dict[str, Any]:
    return {"name": name, "type": "text"}


def number(name: str) -> dict[str, Any]:
    return {"name": name, "type": "number"}


def datetime_field(name: str) -> dict[str, Any]:
    return {"name": name, "type": "datetime"}


def created_at(name: str) -> dict[str, Any]:
    return {"name": name, "type": "created_at"}


def select(name: str, options: list[str]) -> dict[str, Any]:
    return {"name": name, "type": "select", "multiple": False, "options": [{"name": item} for item in options]}


SCHEMAS: dict[str, list[dict[str, Any]]] = {
    "Thoughts": [
        text("Thought ID"), text("标题"), text("内容"),
        select("类型", ["灵感", "观点", "疑问", "观察", "待办", "其他"]),
        text("来源平台"), select("状态", ["新记录", "已整理", "已转选题", "已归档"]),
        text("AI整理"), text("Topic IDs"), text("Source IDs"), text("Question IDs"),
        text("Inbox"), created_at("Created At"), datetime_field("Updated At"),
    ],
    "Topics": [
        text("Topic ID"), text("主题名称"),
        select("类型", ["学习主题", "研究主题", "创作选题", "项目"]),
        text("描述"), select("状态", ["探索中", "研究中", "待创作", "创作中", "已完成", "归档"]), select("下一步", ["确认是否成题", "补充资料", "开始研究", "补充证据", "确认研究结论", "开始创作", "审阅稿件", "无需处理"]),
        text("Source IDs"), text("Note IDs"), text("Thought IDs"), text("Question IDs"),
        text("Evidence IDs"), text("Draft IDs"), created_at("Created At"), datetime_field("Updated At"),
    ],
    "Evidence": [
        text("Evidence ID"), text("标题"), text("内容摘要"), text("原始来源"),
        select("来源类型", ["文章", "报告", "视频", "网页", "书籍", "其他"]),
        text("Source ID"), text("Topic ID"), text("Question ID"), text("可信度"), text("备注"),
        created_at("Created At"),
    ],
    "Drafts": [
        text("Draft ID"), text("标题"),
        select("内容类型", ["文章", "视频口播稿", "短视频脚本", "研究报告", "学习分享", "其他"]),
        text("Topic ID"), text("Evidence IDs"), text("大纲"), text("内容文档"),
        select("状态", ["构思", "提纲", "初稿", "修改中", "完成", "发布"]),
        created_at("Created At"), datetime_field("Updated At"),
    ],
    "Knowledge Links": [
        text("Link ID"), text("From Type"), text("From ID"), text("Relation"),
        text("To Type"), text("To ID"), number("Confidence"), created_at("Created At"),
    ],
    "收集箱": [
        text("输入类型"), text("原始输入"), text("来源平台"), select("状态", ["待处理", "处理中", "已完成", "失败"]),
        text("关键词"), text("内容摘要"), text("来源链接"), text("源记录ID"), text("处理任务"), datetime_field("创建时间"),
    ],
    "关键词词云": [text("关键词"), number("频次"), datetime_field("最近出现"), text("代表记录")],
    "主题工作台": [
        text("主题名称"), select("类型", ["学习主题", "研究主题", "创作选题", "项目"]),
        select("状态", ["探索中", "研究中", "待创作", "创作中", "已完成", "归档"]),
        select("下一步", ["确认是否成题", "补充资料", "开始研究", "补充证据", "确认研究结论", "开始创作", "审阅稿件", "无需处理"]),
        text("描述"), number("灵感数"), number("笔记数"), number("问题数"), number("证据数"), number("稿件数"), datetime_field("更新时间"), text("Topic ID"),
    ],
    "主题深入": [
        text("标题"), text("主题名称"), select("子项类型", ["灵感", "资料", "笔记", "问题", "证据", "稿件"]), text("摘要"), text("状态"), text("来源"), text("相关编号"), datetime_field("更新时间"), text("Topic ID"),
    ],
    "创作发布": [
        text("稿件标题"), select("内容类型", ["文章", "视频口播稿", "短视频脚本", "研究报告", "学习分享", "其他"]),
        select("状态", ["构思", "提纲", "初稿", "修改中", "完成", "发布"]), text("主题名称"), number("证据数"), text("内容文档"),
        select("下一步", ["确认大纲", "生成初稿", "审阅初稿", "修改稿件", "制作视频", "发布", "无需处理"]), datetime_field("更新时间"), text("Draft ID"),
    ],
    "Reviews": [
        text("Review ID"), select("类型", ["周报", "月报", "专题复盘", "知识复习"]),
        datetime_field("范围开始"), datetime_field("范围结束"), text("标题"), text("摘要"),
        text("报告文档"), select("状态", ["待生成", "已完成", "失败"]),
        created_at("Created At"), datetime_field("Updated At"),
    ],
}

EXISTING_FIELDS: dict[str, list[dict[str, Any]]] = {
    "Inbox": [text("Thought ID")],
    "Sources": [text("Topic IDs"), text("Note IDs"), text("Question IDs"), text("学习档案")],
    "Notes": [text("Topic IDs"), text("Source ID"), select("Status", ["草稿", "已整理", "已归档"]), datetime_field("Updated At"), datetime_field("Review Due At"), number("Review Count"), datetime_field("Last Reviewed At")],
    "Questions": [text("Topic IDs"), text("Evidence IDs"), text("研究结论"), text("Source ID"), select("来源类型", ["视频", "文章", "主题推演", "手工"]), select("问题性质", ["视频原文", "AI延伸"]), datetime_field("Updated At")],
}

VIEWS: dict[str, list[tuple[str, dict[str, Any] | None]]] = {
    "Inbox": [("待处理", {"logic": "and", "conditions": [["状态", "==", "待处理"]]}), ("失败", {"logic": "and", "conditions": [["状态", "==", "失败"]]}), ("视频链接", {"logic": "and", "conditions": [["输入类型", "==", "视频链接"]]})],
    "Thoughts": [("新记录", {"logic": "and", "conditions": [["状态", "==", "新记录"]]}), ("已转选题", {"logic": "and", "conditions": [["状态", "==", "已转选题"]]})],
    "Topics": [("研究中", {"logic": "and", "conditions": [["状态", "==", "研究中"]]}), ("待创作", {"logic": "and", "conditions": [["状态", "==", "待创作"]]}), ("全部主题", None)],
    "Questions": [("待研究", {"logic": "and", "conditions": [["状态", "==", "待研究"]]}), ("高优先级", {"logic": "and", "conditions": [["优先级", "==", "P1"]]})],
    "Agent Jobs": [("待执行", {"logic": "and", "conditions": [["Status", "==", "pending"]]}), ("失败重试", {"logic": "or", "conditions": [["Status", "==", "failed"], ["Status", "==", "retry_pending"]]}), ("已完成", {"logic": "and", "conditions": [["Status", "==", "completed"]]})],
    "Evidence": [("证据库", None)],
    "Drafts": [("创作稿件", None)],
    "Reviews": [("复盘记录", None)],
    "Notes": [("知识笔记", None)],
    "Sources": [("视频学习库", None)],
}


class Provisioner:
    def __init__(self, config: AgentAppConfig) -> None:
        self.config = config
        self.cli = LarkCli()

    def run(self) -> dict[str, Any]:
        tables = self._tables()
        result: dict[str, Any] = {"created_tables": [], "added_fields": [], "created_views": [], "filtered_views": [], "errors": []}
        for name, fields in SCHEMAS.items():
            if name in tables:
                continue
            try:
                self.cli.create_table(base_token=self.config.base_token, name=name, fields=fields)
                result["created_tables"].append(name)
                tables = self._tables()
            except FeishuCliError as exc:
                result["errors"].append(f"table {name}: {exc}")
        for table, fields in EXISTING_FIELDS.items():
            current = set(self._field_names(table))
            missing = [field for field in fields if field["name"] not in current]
            if not missing:
                continue
            try:
                self.cli.create_fields(base_token=self.config.base_token, table_id=table, fields=missing)
                result["added_fields"].append({"table": table, "fields": [item["name"] for item in missing]})
            except FeishuCliError as exc:
                result["errors"].append(f"fields {table}: {exc}")
        for table, items in VIEWS.items():
            views = self._views(table)
            for name, filter_config in items:
                view_id = views.get(name)
                if not view_id:
                    try:
                        self.cli.create_view(base_token=self.config.base_token, table_id=table, name=name)
                        view_id = self._views(table).get(name)
                        result["created_views"].append({"table": table, "name": name, "view_id": view_id})
                    except FeishuCliError as exc:
                        result["errors"].append(f"view {table}/{name}: {exc}")
                        continue
                if filter_config and view_id:
                    try:
                        self._set_filter_with_retry(table, view_id, filter_config)
                        result["filtered_views"].append({"table": table, "name": name, "view_id": view_id})
                    except FeishuCliError as exc:
                        result["errors"].append(f"filter {table}/{name}: {exc}")
        result["ok"] = not result["errors"]
        return result

    def _tables(self) -> dict[str, str]:
        data = self.cli.run_json(["base", "+table-list", "--base-token", self.config.base_token, "--as", "user"]).get("data", {})
        return {str(item["name"]): str(item["id"]) for item in data.get("tables", []) if isinstance(item, dict) and item.get("name") and item.get("id")}

    def _field_names(self, table: str) -> list[str]:
        result = self.cli.run_json(["base", "+field-list", "--base-token", self.config.base_token, "--table-id", table, "--as", "user", "--json"])
        return [str(item.get("name")) for item in result.get("data", {}).get("fields", []) if isinstance(item, dict)]

    def _views(self, table: str) -> dict[str, str]:
        result = self.cli.run_json(["base", "+view-list", "--base-token", self.config.base_token, "--table-id", table, "--as", "user", "--json"])
        data = result.get("data", {})
        rows = data.get("views") or data.get("items") or []
        return {str(item.get("name")): str(item.get("id") or item.get("view_id")) for item in rows if isinstance(item, dict) and (item.get("id") or item.get("view_id"))}

    def _set_filter_with_retry(self, table: str, view_id: str, filter_config: dict[str, Any]) -> None:
        last_error: Exception | None = None
        for attempt in range(5):
            try:
                self.cli.set_view_filter(base_token=self.config.base_token, table_id=table, view_id=view_id, filter_config=filter_config)
                time.sleep(0.8)
                return
            except FeishuCliError as exc:
                last_error = exc
                if "limited" not in str(exc).lower() and "800004135" not in str(exc):
                    raise
                time.sleep(1.5 * (attempt + 1))
        if last_error:
            raise last_error


def main() -> int:
    parser = argparse.ArgumentParser(description="Idempotently provision Phase 3-5 Feishu tables, fields, and views.")
    parser.add_argument("--config", default=str(ROOT / "config" / "local.json"))
    args = parser.parse_args()
    config = AgentAppConfig.from_file(Path(args.config))
    result = Provisioner(config).run()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())


