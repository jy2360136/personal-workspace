from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "backend" / "examples" / "feishu_workflow.template.json"


def json_escape(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)[1:-1]


def render(args: argparse.Namespace) -> Path:
    template = TEMPLATE.read_text(encoding="utf-8")
    replacements = {
        "{{CLIENT_TOKEN}}": uuid.uuid4().hex,
        "{{WORKFLOW_TITLE}}": json_escape(args.workflow_title),
        "{{TABLE_NAME}}": json_escape(args.table_name),
        "{{INPUT_FIELD}}": json_escape(args.input_field),
        "{{INPUT_FIELD_ID}}": json_escape(args.input_field_id),
        "{{OUTPUT_FIELD}}": json_escape(args.output_field),
        "{{BRIDGE_URL}}": json_escape(args.bridge_url),
        "{{BRIDGE_TOKEN}}": json_escape(args.bridge_token),
    }
    for marker, value in replacements.items():
        template = template.replace(marker, value)
    if "{{" in template:
        raise RuntimeError("unresolved workflow template placeholders remain")

    parsed = json.loads(template)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(parsed, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return output


def create_workflow(base_token: str, workflow_file: Path) -> dict:
    run_js = ROOT / "node_modules" / "@larksuite" / "cli" / "scripts" / "run.js"
    if run_js.exists():
        command = ["node", str(run_js)]
    else:
        executable = shutil.which("lark-cli")
        if not executable:
            raise RuntimeError("lark-cli is not installed")
        command = [executable]

    completed = subprocess.run(
        [
            *command,
            "base",
            "+workflow-create",
            "--base-token",
            base_token,
            "--json",
            f"@{workflow_file}",
            "--as",
            "user",
        ],
        cwd=ROOT,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        timeout=60,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError((completed.stderr or completed.stdout)[:2000])
    value = json.loads(completed.stdout)
    if not value.get("ok"):
        raise RuntimeError(json.dumps(value, ensure_ascii=False)[:2000])
    return value


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Render or create the Feishu Base-to-Local-Agent workflow"
    )
    parser.add_argument("--bridge-url", required=True)
    parser.add_argument(
        "--bridge-token", default=os.environ.get("LOCAL_AGENT_BRIDGE_TOKEN", "")
    )
    parser.add_argument("--table-name", default="AI字段验证")
    parser.add_argument("--input-field", default="输入文本")
    parser.add_argument("--input-field-id", required=True)
    parser.add_argument("--output-field", default="输出文本")
    parser.add_argument("--workflow-title", default="新增记录后调用 Local Agent")
    parser.add_argument(
        "--output", default=str(ROOT / "examples" / "feishu_workflow.rendered.json")
    )
    parser.add_argument("--create", action="store_true")
    parser.add_argument("--base-token")
    args = parser.parse_args()

    if args.create and not args.base_token:
        parser.error("--base-token is required with --create")
    if not args.bridge_token:
        parser.error("--bridge-token or LOCAL_AGENT_BRIDGE_TOKEN is required")

    workflow_file = render(args)
    result = {"rendered": str(workflow_file)}
    if args.create:
        result["created"] = create_workflow(args.base_token, workflow_file)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RuntimeError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        raise SystemExit(1)