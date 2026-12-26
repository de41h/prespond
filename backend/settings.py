from pathlib import Path

from pydantic import Field, NonNegativeInt
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).with_name(".env"),
        extra="forbid",
        str_min_length=1,
        hide_input_in_errors=True,
    )

    database_url: str
    session_secret: str = Field(min_length=32)
    user_minutes: NonNegativeInt = 20
    site_minutes: NonNegativeInt = 120
    google_client_id: str
    google_client_secret: str
    google_redirect_uri: str
    sarvam_api_key: str


def tortoise_url(url: str) -> str:
    base, _, query = url.partition("?")
    return f"{base}?ssl=true" if "sslmode=" in query else url


settings = Settings()  # pyright: ignore[reportCallIssue]

TORTOISE_ORM = {
    "connections": {"default": tortoise_url(settings.database_url)},
    "apps": {"models": {"models": ["models"], "migrations": "migrations"}},
}
