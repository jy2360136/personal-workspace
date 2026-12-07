from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_DIRS = [
    "archive/changelog",
    "archive/references",
    "archive/tasks",
    "backend",
    "data",
    "docs/current",
    "docs/work/open-issues",
    "docs/work/tasks",
    "logs",
    "scripts",
    "tests",
    "test-results",
    "tmp",
    "tools",
]
DISALLOWED_ROOT_PATTERNS = [
    "*.ndjson",
    "*.jsonl",
    "*.log",
    "*.tmp",
    "*.png",
    "*.jpg",
    "*.jpeg",
    "task_plan.md",
    "progress.md",
    "findings.md",
]


def main() -> int:
    errors: list[str] = []
    for relative in REQUIRED_DIRS:
        if not (ROOT / relative).is_dir():
            errors.append(f"missing directory: {relative}")

    for name in ("AGENTS.md", "README.md", "docs/README.md"):
        if not (ROOT / name).is_file():
            errors.append(f"missing file: {name}")

    for pattern in DISALLOWED_ROOT_PATTERNS:
        for path in ROOT.glob(pattern):
            if path.is_file():
                errors.append(f"temporary/root artifact: {path.name}")

    if (ROOT / "src").exists():
        errors.append("legacy src/ directory still exists")

    if errors:
        print("Workspace hygiene check failed:")
        for error in errors:
            print(f"- {error}")
        return 1

    print("Workspace hygiene check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())