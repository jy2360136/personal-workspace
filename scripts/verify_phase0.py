from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from phase0_agent import ModelAdapterError, OpenCodeGoAdapter, OpenCodeGoConfig  # noqa: E402


def load_codex_provider_config(path: Path) -> dict[str, str]:
    try:
        import tomllib
    except ModuleNotFoundError as exc:
        raise RuntimeError("Python 3.11+ is required") from exc

    data = tomllib.loads(path.read_text(encoding="utf-8"))
    provider = (
        data.get("model_providers", {}).get("custom", {})
        if isinstance(data.get("model_providers"), dict)
        else {}
    )
    token = provider.get("experimental_bearer_token")
    if not isinstance(token, str) or not token:
        raise RuntimeError("experimental_bearer_token not found in Codex config")
    return {
        "api_key": token,
        "base_url": str(provider.get("base_url") or "https://opencode.ai/zen/go/v1"),
        "model": str(data.get("model") or "deepseek-v4.1-flash"),
    }


def run_lark_cli(args: list[str]) -> dict[str, Any] | None:
    run_js = ROOT / "node_modules" / "@larksuite" / "cli" / "scripts" / "run.js"
    if run_js.exists():
        command = ["node", str(run_js), *args]
    else:
        executable = shutil.which("lark-cli")
        if not executable:
            return None
        command = [executable, *args]

    completed = subprocess.run(
        command,
        cwd=ROOT,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        timeout=60,
        check=False,
    )
    raw = completed.stdout.strip() or completed.stderr.strip()
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        return {"ok": completed.returncode == 0, "output": raw[:1000]}
    return value if isinstance(value, dict) else {"ok": False, "output": raw[:1000]}


def redact_status(status: dict[str, Any]) -> dict[str, Any]:
    identities = status.get("identities", {})
    user = identities.get("user", {}) if isinstance(identities, dict) else {}
    bot = identities.get("bot", {}) if isinstance(identities, dict) else {}
    authenticated = (
        user.get("tokenStatus") == "valid"
        or user.get("status") == "ready"
        or bot.get("status") == "ready"
    )
    return {
        "ok": status.get("ok", authenticated),
        "appId": status.get("appId"),
        "brand": status.get("brand"),
        "identity": status.get("identity"),
        "user": {
            "status": user.get("status"),
            "available": user.get("available"),
            "tokenStatus": user.get("tokenStatus"),
        },
        "bot": {
            "status": bot.get("status"),
            "available": bot.get("available"),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify the Phase 0 integration path")
    parser.add_argument("--live", action="store_true", help="call OpenCode Go")
    parser.add_argument(
        "--from-codex-config",
        action="store_true",
        help="load the existing OpenCode Go provider from Codex config",
    )
    parser.add_argument(
        "--codex-config",
        type=Path,
        default=Path.home() / ".codex" / "config.toml",
    )
    parser.add_argument("--check-lark", action="store_true")
    parser.add_argument("--base-token")
    args = parser.parse_args()

    if args.from_codex_config:
        loaded = load_codex_provider_config(args.codex_config)
        os.environ.setdefault("OPENCODE_GO_API_KEY", loaded["api_key"])
        os.environ.setdefault("OPENCODE_GO_BASE_URL", loaded["base_url"])
        os.environ.setdefault("OPENCODE_GO_MODEL", loaded["model"])

    config = OpenCodeGoConfig.from_env()
    result: dict[str, Any] = {
        "model": config.model,
        "base_url": config.base_url,
        "live": args.live,
    }

    if args.live:
        adapter = OpenCodeGoAdapter(config)
        model_result = adapter.generate_text(
            "Only reply with OK", max_output_tokens=16
        )
        result["model_call"] = {
            "ok": True,
            "text": model_result.text,
            "response_id": model_result.response_id,
            "usage": dict(model_result.usage),
        }

    if args.check_lark:
        status = run_lark_cli(["auth", "status"])
        result["lark_auth"] = redact_status(status) if status else {"ok": False}
        result["lark_doctor"] = run_lark_cli(["doctor"])
        if args.base_token:
            result["lark_workflows"] = run_lark_cli(
                [
                    "base",
                    "+workflow-list",
                    "--base-token",
                    args.base_token,
                    "--as",
                    "user",
                ]
            )

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ModelAdapterError, RuntimeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        raise SystemExit(1)