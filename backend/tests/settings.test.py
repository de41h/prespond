import os

os.environ.setdefault("DATABASE_URL", "postgresql://localhost/test")

from settings import tortoise_url


def test_neon_url_keeps_ssl_on():
    neon = "postgresql://u:p@ep-x-pooler.neon.tech/db?sslmode=require&channel_binding=require"
    assert tortoise_url(neon) == "postgresql://u:p@ep-x-pooler.neon.tech/db?ssl=true"


def test_local_url_is_unchanged():
    local = "postgresql://u:p@localhost:5432/db"
    assert tortoise_url(local) == local
