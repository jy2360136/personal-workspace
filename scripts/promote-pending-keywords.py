from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from phase0_agent.config import AgentAppConfig  # noqa: E402
from phase0_agent.feishu_cli import LarkCli  # noqa: E402
from phase0_agent.knowledge import KnowledgeService  # noqa: E402


def text(value):
    if isinstance(value, list):
        return " ".join(text(item) for item in value)
    if isinstance(value, dict):
        return str(value.get("text") or value.get("name") or value.get("value") or "")
    return str(value or "").strip()


def main() -> int:
    parser = argparse.ArgumentParser(description="Promote keyword rows marked 待处理 into Topics.")
    parser.add_argument("--config", default=str(ROOT / "config" / "local.json"))
    args = parser.parse_args()
    config = AgentAppConfig.from_file(Path(args.config))
    cli = LarkCli()
    knowledge = KnowledgeService(config, cli=cli)
    rows = cli.list_records(base_token=config.base_token, table_id=config.tables.keyword_stats, fields=[], limit=2000, as_identity="user")
    promoted = []
    for row in rows:
        if text(row.get("转为主题")) != "待处理":
            continue
        keyword = text(row.get("关键词"))
        if not keyword:
            continue
        topic = knowledge.create_topic(name=keyword, topic_type="学习主题", description=f"由高频关键词“{keyword}”升级而来", status="探索中")
        topic_id = text(topic.get("Topic ID"))
        cli.batch_update(base_token=config.base_token, table_id=config.tables.keyword_stats, updates={text(row.get("record_id")): {"转为主题": "已转主题", "Topic ID": topic_id}}, as_identity="user")
        promoted.append({"keyword": keyword, "topic_id": topic_id})
    print(json.dumps({"ok": True, "promoted": promoted}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
