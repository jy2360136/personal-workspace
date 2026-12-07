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
from phase0_agent.feishu_cli import LarkCli  # noqa: E402


def text(name: str) -> dict[str, Any]: return {"name": name, "type": "text"}
def number(name: str) -> dict[str, Any]: return {"name": name, "type": "number"}
def dt(name: str) -> dict[str, Any]: return {"name": name, "type": "datetime"}
def select(name: str, options: list[str]) -> dict[str, Any]: return {"name": name, "type": "select", "multiple": False, "options": [{"name": x} for x in options]}


SCHEMAS = {
    "主题工作台": [text("主题名称"), text("父主题"), number("层级"), number("子主题数"), select("类型", ["学习主题", "研究主题", "创作选题", "项目"]), select("状态", ["探索中", "研究中", "待创作", "创作中", "已完成", "归档"]), select("下一步", ["确认是否成题", "补充资料", "开始研究", "补充证据", "确认研究结论", "开始创作", "审阅稿件", "无需处理"]), text("描述"), number("灵感数"), number("笔记数"), number("直接笔记数"), number("问题数"), number("证据数"), number("稿件数"), dt("更新时间"), text("Topic ID")],
    "主题深入": [text("标题"), text("主题名称"), text("父主题"), number("层级"), select("子项类型", ["灵感", "资料", "笔记", "问题", "证据", "稿件"]), text("摘要"), text("状态"), text("来源"), text("相关编号"), dt("更新时间"), text("Topic ID"), select("主题类型", ["学习主题", "研究主题", "创作选题", "项目"]), select("主题状态", ["探索中", "研究中", "待创作", "创作中", "已完成", "归档"]), select("下一步", ["确认是否成题", "补充资料", "开始研究", "补充证据", "确认研究结论", "开始创作", "审阅稿件", "无需处理"])],
    "创作发布": [text("稿件标题"), select("内容类型", ["文章", "视频口播稿", "短视频脚本", "研究报告", "学习分享", "其他"]), select("状态", ["构思", "提纲", "初稿", "修改中", "完成", "发布"]), text("主题名称"), number("证据数"), text("内容文档"), select("下一步", ["确认大纲", "生成初稿", "审阅初稿", "修改稿件", "制作视频", "发布", "无需处理"]), dt("更新时间"), text("Draft ID")],
}


class Provisioner:
    def __init__(self, config: AgentAppConfig) -> None:
        self.config = config
        self.cli = LarkCli()

    def run(self) -> dict[str, Any]:
        result: dict[str, Any] = {"created_tables": [], "created_views": [], "created_folders": [], "errors": []}
        tables = self._tables()
        for name, fields in SCHEMAS.items():
            if name not in tables:
                self.cli.create_table(base_token=self.config.base_token, name=name, fields=fields)
                result["created_tables"].append(name)
                tables = self._tables()
        self._ensure_view(self.config.tables.workbench_topic_items, "按主题分组", visible=["父主题", "主题名称", "层级", "主题类型", "主题状态", "下一步", "子项类型", "标题", "摘要", "状态", "来源", "更新时间"], group="主题名称", result=result)
        self._ensure_view(self.config.tables.workbench_drafts, "表格", visible=["稿件标题", "内容类型", "状态", "主题名称", "证据数", "内容文档", "下一步", "更新时间"], result=result)
        self._ensure_folders_and_moves(result)
        result["ok"] = not result["errors"]
        return result

    def _tables(self) -> dict[str, str]:
        response = self.cli.run_json(["base", "+table-list", "--base-token", self.config.base_token, "--as", "user", "--json"])
        return {str(item.get("name")): str(item.get("id")) for item in response.get("data", {}).get("tables", [])}

    def _views(self, table: str) -> dict[str, str]:
        response = self.cli.run_json(["base", "+view-list", "--base-token", self.config.base_token, "--table-id", table, "--as", "user", "--json"])
        data = response.get("data", {})
        rows = data.get("views") or data.get("items") or []
        return {str(item.get("name")): str(item.get("id") or item.get("view_id")) for item in rows if item.get("id") or item.get("view_id")}

    def _ensure_view(self, table: str, name: str, *, visible: list[str], group: str = "", sort: list[dict[str, Any]] | None = None, result: dict[str, Any]) -> None:
        views = self._views(table)
        view_id = views.get(name)
        if not view_id:
            response = self.cli.run_json(["base", "+view-create", "--base-token", self.config.base_token, "--table-id", table, "--json", json.dumps({"name": name, "type": "grid"}, ensure_ascii=False), "--as", "user"])
            view_id = response.get("data", {}).get("views", [{}])[0].get("id")
            result["created_views"].append({"table": table, "name": name, "view_id": view_id})
        if not view_id: return
        self.cli.run_json(["base", "+view-set-visible-fields", "--base-token", self.config.base_token, "--table-id", table, "--view-id", view_id, "--json", json.dumps({"visible_fields": visible}, ensure_ascii=False), "--as", "user"])
        if group:
            self.cli.run_json(["base", "+view-set-group", "--base-token", self.config.base_token, "--table-id", table, "--view-id", view_id, "--json", json.dumps({"group_config": [{"field": group, "desc": False}]}, ensure_ascii=False), "--as", "user"])
        if sort:
            self.cli.run_json(["base", "+view-set-sort", "--base-token", self.config.base_token, "--table-id", table, "--view-id", view_id, "--json", json.dumps({"sort_config": sort}, ensure_ascii=False), "--as", "user"])

    def _folders_and_moves(self) -> tuple[dict[str, str], dict[str, str]]:
        response = self.cli.run_json(["base", "+base-block-list", "--base-token", self.config.base_token, "--as", "user", "--json"])
        blocks = response.get("data", {}).get("blocks", [])
        folders = {str(item.get("name")): str(item.get("id")) for item in blocks if item.get("type") == "folder"}
        table_parents = {str(item.get("id")): str(item.get("parent_id") or "") for item in blocks if item.get("type") == "table"}
        return folders, table_parents

    def _ensure_folders_and_moves(self, result: dict[str, Any]) -> None:
        folders, parents = self._folders_and_moves()
        desired = ["01 收集箱", "02 主题深入", "03 创作发布", "99 系统数据（勿动）"]
        for name in desired:
            if name not in folders:
                response = self.cli.run_json(["base", "+base-block-create", "--base-token", self.config.base_token, "--type", "folder", "--name", name, "--as", "user", "--json"])
                folder_id = response.get("data", {}).get("block", {}).get("id")
                if folder_id: folders[name] = folder_id; result["created_folders"].append({"name": name, "id": folder_id})
        table_map = self._tables()
        move_specs = [(folders.get("01 收集箱"), [self.config.tables.workbench_inbox]), (folders.get("02 主题深入"), [self.config.tables.workbench_topics, self.config.tables.workbench_topic_items]), (folders.get("03 创作发布"), [self.config.tables.workbench_drafts])]
        for parent, names in move_specs:
            if not parent: continue
            for name in names:
                block_id = table_map.get(name)
                if block_id and parents.get(block_id) != parent:
                    self.cli.run_json(["base", "+base-block-move", "--base-token", self.config.base_token, "--block-id", block_id, "--parent-id", parent, "--as", "user"])
                    time.sleep(0.3)


    def _ensure_wordcloud_dashboard(self, result: dict[str, Any]) -> None:
        dashboards = self.cli.run_json(["base", "+dashboard-list", "--base-token", self.config.base_token, "--as", "user", "--json"]).get("data", {}).get("items", [])
        dashboard_id = next((str(item.get("dashboard_id")) for item in dashboards if item.get("name") == "收集箱关键词词云"), "")
        if not dashboard_id:
            response = self.cli.run_json(["base", "+dashboard-create", "--base-token", self.config.base_token, "--name", "收集箱关键词词云", "--theme-style", "SimpleBlue", "--as", "user", "--json"])
            dashboard_id = str(response.get("data", {}).get("dashboard", {}).get("dashboard_id") or "")
        if not dashboard_id:
            return
        folders, _ = self._folders_and_moves()
        collect_folder = folders.get("01 收集箱")
        if collect_folder:
            self.cli.run_json(["base", "+base-block-move", "--base-token", self.config.base_token, "--block-id", dashboard_id, "--parent-id", collect_folder, "--as", "user"])
        blocks = self.cli.run_json(["base", "+dashboard-block-list", "--base-token", self.config.base_token, "--dashboard-id", dashboard_id, "--as", "user", "--json"]).get("data", {})
        names = {str(item.get("block_name") or item.get("name")) for item in (blocks.get("items") or blocks.get("blocks") or [])}
        if "灵感关键词词云" not in names:
            self.cli.run_json(["base", "+dashboard-block-create", "--base-token", self.config.base_token, "--dashboard-id", dashboard_id, "--name", "灵感关键词词云", "--type", "wordCloud", "--data-config", json.dumps({"table_name": self.config.tables.keyword_stats, "series": [{"field_name": "频次", "rollup": "SUM"}], "group_by": [{"field_name": "关键词", "mode": "integrated"}]}, ensure_ascii=False), "--position", json.dumps({"x": 0, "y": 0, "w": 12, "h": 8}), "--as", "user", "--json"])


def main() -> int:
    parser = argparse.ArgumentParser(description="Create/repair user-facing workbench projection tables and views.")
    parser.add_argument("--config", default=str(ROOT / "config" / "local.json"))
    args = parser.parse_args()
    result = Provisioner(AgentAppConfig.from_file(Path(args.config))).run()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
