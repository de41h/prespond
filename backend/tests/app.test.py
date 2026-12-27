import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from tortoise import Tortoise
from tortoise.exceptions import OperationalError

from main import app

BACKEND = Path(__file__).parents[1]
PUBLIC = {
    "/api/health",
    "/api/auth/google",
    "/api/auth/google/callback",
    "/api/auth/logout",
}
ROUTES = [
    (method, path)
    for path, methods in app.openapi()["paths"].items()
    for method in methods
]


async def test_health(client):
    reply = await client.get("/api/health")
    assert (reply.status_code, reply.json()) == (200, {"status": "ok"})


async def test_health_fails_without_a_database(client):
    await Tortoise.get_connection("default").execute_script("DROP TABLE attempts")
    with pytest.raises(OperationalError):
        await client.get("/api/health")


@pytest.mark.parametrize(
    ("method", "path"), [route for route in ROUTES if route[1] not in PUBLIC]
)
async def test_route_needs_a_sign_in(client, method, path):
    url = path.format(slug="s", attempt_id="00000000-0000-0000-0000-000000000000")
    assert (await client.request(method, url)).status_code == 401


def test_every_public_route_still_exists():
    assert PUBLIC <= {path for _, path in ROUTES}


def test_migrations_match_the_models(tmp_path):
    copy = tmp_path / "backend"
    skip = shutil.ignore_patterns(".*", "__pycache__", "tests")
    shutil.copytree(BACKEND, copy, ignore=skip)
    env = os.environ | {"DATABASE_URL": f"sqlite://{tmp_path}/test.db"}

    def tortoise(command):
        tool = Path(sys.executable).with_name("tortoise")
        result = subprocess.run(
            [tool, command],
            cwd=copy,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        assert result.returncode == 0, result.stdout
        return result.stdout

    tortoise("migrate")
    result = tortoise("makemigrations")
    assert "No changes detected" in result, result
