from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Telegram
    bot_token: SecretStr
    admin_ids: Annotated[list[int], NoDecode] = Field(min_length=1)

    # Database & i18n
    db_path: Path = Path("bot.db")
    default_language: Literal["ru", "uz"] = "ru"

    # Rate limiting
    rate_limit_rps: float = Field(default=2.0, gt=0)

    # Google Sheets (used from Stage 7)
    google_service_account_file: Path = Path("secrets/service_account.json")
    google_sheet_id: str = ""
    sheets_leads_worksheet: str = "Leads"
    sheets_catalog_worksheet: str = "Catalog"

    # PayTechUZ & FastAPI webhook (used from Stage 9)
    paytech_merchant_id: str = ""
    paytech_secret_key: SecretStr = SecretStr("")
    paytech_sandbox: bool = False
    webhook_host: str = "127.0.0.1"
    webhook_port: int = Field(default=8080, ge=1, le=65535)

    @field_validator("bot_token")
    @classmethod
    def validate_bot_token(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value().strip()
        if not raw or raw == "your_telegram_bot_token_here":
            raise ValueError("BOT_TOKEN must be set to a real Telegram bot token.")
        return SecretStr(raw)

    @field_validator("admin_ids", mode="before")
    @classmethod
    def parse_admin_ids(cls, value: object) -> list[int]:
        if isinstance(value, str):
            parts = [item.strip() for item in value.split(",") if item.strip()]
            if not parts:
                raise ValueError("ADMIN_IDS must contain at least one integer Telegram ID.")
            try:
                return [int(item) for item in parts]
            except ValueError as exc:
                raise ValueError("ADMIN_IDS must be comma-separated integers.") from exc
        if isinstance(value, list):
            return [int(item) for item in value]
        if isinstance(value, int):
            return [value]
        raise ValueError("ADMIN_IDS must be a comma-separated string of integers.")


def load_settings() -> Settings:
    return Settings()
