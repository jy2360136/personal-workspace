from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    app_name: str = "Personal AI OS"
    database_url: str = f"sqlite:///{(ROOT / 'data' / 'personal_ai_os.db').as_posix()}"
    secret_key: str = "change-me-local-development-key"
    access_token_minutes: int = 60 * 24 * 14
    admin_username: str = "admin"
    admin_password: str = "admin"
    environment: str = "development"
    cookie_secure: bool = False
    agent_api_token: str = "change-me-agent-token"
    allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    model_config = SettingsConfigDict(env_prefix="PERSONAL_AI_OS_", env_file=str(ROOT / ".env"), extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
