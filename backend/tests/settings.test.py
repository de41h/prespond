import pytest
from pydantic import ValidationError

from settings import Settings, tortoise_url

REQUIRED = [
    "DATABASE_URL",
    "SESSION_SECRET",
    "GOOGLE_CLIENT_ID",
    "GOOGLE_CLIENT_SECRET",
    "GOOGLE_REDIRECT_URI",
    "SARVAM_API_KEY",
]


@pytest.fixture
def load(tmp_path, monkeypatch):
    def load(line=""):
        monkeypatch.delenv(line.split("=")[0], raising=False)
        env = tmp_path / ".env"
        env.write_text(line)
        options = {"_env_file": env}
        return Settings(**options)

    return load


@pytest.mark.parametrize(
    "line",
    [
        *REQUIRED,
        *(f"{name}=" for name in REQUIRED),
        "SESSION_SECRET=" + "x" * 31,
        "USER_MINUTES=-1",
        "SITE_MINUTES=-1",
        "USER_MINUTES=lots",
        "USER_MINUTE=20",
    ],
)
def test_bad_settings_are_refused_without_showing_values(load, line):
    with pytest.raises(ValidationError) as error:
        load(line)
    name = line.split("=")[0].lower()
    assert [e["loc"] for e in error.value.errors()] == [(name,)]
    assert "input_value" not in str(error.value)


@pytest.mark.parametrize(
    ("line", "name", "value"),
    [
        ("SESSION_SECRET=" + "x" * 32, "session_secret", "x" * 32),
        ("USER_MINUTES=0", "user_minutes", 0),
        ("USER_MINUTES", "user_minutes", 20),
        ("SITE_MINUTES", "site_minutes", 120),
    ],
)
def test_good_settings(load, line, name, value):
    assert getattr(load(line), name) == value


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("postgresql://u:p@h/db?sslmode=require&x=1", "postgresql://u:p@h/db?ssl=true"),
        ("postgresql://u:p@h/db?x=1", "postgresql://u:p@h/db?x=1"),
        ("postgresql://u:p@h:5432/db", "postgresql://u:p@h:5432/db"),
    ],
)
def test_neon_url_keeps_ssl_on(url, expected):
    assert tortoise_url(url) == expected
