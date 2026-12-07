from __future__ import annotations

import argparse
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from personal_ai_os.config import get_settings  # noqa: E402
from phase0_agent.cli import load_dotenv  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="根据废弃反馈重建 Personal AI OS 学习画像。")
    parser.add_argument("--base-url", default="http://127.0.0.1:8008")
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args()

    load_dotenv()
    settings = get_settings()
    with httpx.Client(base_url=args.base_url.rstrip("/"), timeout=180.0) as client:
        login = client.post("/api/auth/login", json={"username": settings.admin_username, "password": settings.admin_password})
        login.raise_for_status()
        response = client.post("/api/learning/profile/rebuild", json={"limit": args.limit})
        response.raise_for_status()
        profile = response.json()["profile"]
    print(f"version={profile['version']} feedback_count={profile['feedback_count']} chars={len(profile['content'])}")
    print(profile["content"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
