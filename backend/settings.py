from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).with_name(".env"), extra="ignore"
    )

    database_url: str
    session_secret: str = Field(min_length=32)
    user_limit: int = 5
    site_limit: int = 30
    google_client_id: str
    google_client_secret: str
    google_redirect_uri: str = "http://localhost:8000/api/auth/google/callback"


def tortoise_url(url: str) -> str:
    base, _, query = url.partition("?")
    return f"{base}?ssl=true" if "sslmode=" in query else url


settings = Settings()  # pyright: ignore[reportCallIssue]

TORTOISE_ORM = {
    "connections": {"default": tortoise_url(settings.database_url)},
    "apps": {"models": {"models": ["models"], "migrations": "migrations"}},
}
