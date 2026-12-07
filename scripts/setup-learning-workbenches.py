from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(script: str, config: str) -> dict:
    completed = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / script), "--config", config],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr or completed.stdout)
    return json.loads(completed.stdout)


def main() -> int:
    parser = argparse.ArgumentParser(description="Set up and rebuild the user-facing learning workbenches.")
    parser.add_argument("--config", default=str(ROOT / "config" / "local.json"))
    args = parser.parse_args()
    cards = run("setup_knowledge_cards.py", args.config)
    setup = run("setup-workbench-projections.py", args.config)
    rebuild = run("rebuild-workbench-projections.py", args.config)
    print(json.dumps({"ok": cards.get("ok") and setup.get("ok") and rebuild.get("ok"), "cards": cards, "setup": setup, "rebuild": rebuild}, ensure_ascii=False, indent=2))
    return 0 if cards.get("ok") and setup.get("ok") and rebuild.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
