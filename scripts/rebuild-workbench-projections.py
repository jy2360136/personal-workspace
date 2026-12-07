from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from phase0_agent.config import AgentAppConfig  # noqa: E402
from phase0_agent.workbench_projection import WorkbenchProjectionService  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Rebuild user-facing workbench projection tables from technical Feishu tables.")
    parser.add_argument("--config", default=str(ROOT / "config" / "local.json"))
    args = parser.parse_args()
    config = AgentAppConfig.from_file(Path(args.config))
    result = WorkbenchProjectionService(config).rebuild_all()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
