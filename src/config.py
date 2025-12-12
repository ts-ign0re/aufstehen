from __future__ import annotations
from typing import Optional
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    # Telegram
    telegram_bot_token: Optional[str] = None
    telegram_admin_id: Optional[int] = None

    # Slack
    slack_bot_token: Optional[str] = None
    slack_app_token: Optional[str] = None
    slack_admin_id: Optional[str] = None

    # OpenRouter
    openrouter_api_key: str = Field(...)
    openrouter_model: str = "anthropic/claude-3.5-sonnet"

    # Database
    database_url: str = "sqlite+aiosqlite:///./standup.db"

    # Timezone
    timezone: str = "Europe/Moscow"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
