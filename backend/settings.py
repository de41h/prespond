from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).with_name(".env"), extra="ignore"
    )

    database_url: str


def tortoise_url(url: str) -> str:
    base, _, query = url.partition("?")
    return f"{base}?ssl=true" if "sslmode=" in query else url


settings = Settings()  # pyright: ignore[reportCallIssue]

TORTOISE_ORM = {
    "connections": {"default": tortoise_url(settings.database_url)},
    "apps": {"models": {"models": ["models"], "migrations": "migrations"}},
}
