import pytest
from pydantic import ValidationError

from settings import Settings, tortoise_url


@pytest.mark.parametrize(
    "line",
    [
        "SARVAM_API_KEY=",
        "SESSION_SECRET=too-short",
        "USER_MINUTES=-1",
        "USER_MINUTE=20",
    ],
)
def test_bad_settings_stop_the_app_without_showing_values(line, tmp_path, monkeypatch):
    name = line.split("=")[0]
    monkeypatch.delenv(name, raising=False)
    env = tmp_path / ".env"
    env.write_text(line)
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=env)
    assert [e["loc"] for e in error.value.errors()] == [(name.lower(),)]
    assert "input_value" not in str(error.value)


def test_neon_url_keeps_ssl_on():
    neon = "postgresql://u:p@ep-x-pooler.neon.tech/db?sslmode=require&channel_binding=require"
    assert tortoise_url(neon) == "postgresql://u:p@ep-x-pooler.neon.tech/db?ssl=true"


def test_local_url_is_unchanged():
    local = "postgresql://u:p@localhost:5432/db"
    assert tortoise_url(local) == local
