from __future__ import annotations

import ctypes
import json
import subprocess
import sys
from pathlib import Path


def project_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent.parent
    return Path(__file__).resolve().parents[1]


def show_message(message: str, *, error: bool = False) -> None:
    flags = 0x10 if error else 0x40
    ctypes.windll.user32.MessageBoxW(None, message, "Personal AI OS", flags)


def main() -> int:
    root = project_root()
    script = root / "scripts" / "run-local-agent-once.ps1"
    result_path = root / "logs" / "local-agent-run-result.json"
    if not script.exists():
        show_message(f"启动脚本不存在：\n{script}", error=True)
        return 1
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    completed = subprocess.run(
        ["powershell", "-ExecutionPolicy", "Bypass", "-File", str(script), "-NoDialog"],
        cwd=str(root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=creationflags,
        check=False,
    )
    message = "任务已结束。"
    error = completed.returncode != 0
    if result_path.exists():
        try:
            result = json.loads(result_path.read_text(encoding="utf-8-sig"))
            message = str(result.get("message") or message)
            error = error or not bool(result.get("ok"))
        except Exception:
            pass
    elif completed.stderr.strip():
        message = completed.stderr.strip()[-1200:]
    show_message(message, error=error)
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
