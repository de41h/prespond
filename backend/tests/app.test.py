import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path
from uuid import UUID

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
    ("method", "path", "status"),
    [
        ("GET", "/api/x", 404),
        ("DELETE", "/api/health", 405),
        ("GET", "/api/auth/logout", 405),
        ("GET", "/api/scenarios/%00", 404),
        ("GET", "/api/scenarios/..%2Fx", 404),
        ("GET", "/api/scenarios/' OR 1=1", 404),
    ],
)
async def test_odd_requests(client, sign_in, user, method, path, status):
    sign_in(user)
    assert (await client.request(method, path)).status_code == status


@pytest.mark.parametrize(
    ("method", "path"), [route for route in ROUTES if route[1] not in PUBLIC]
)
async def test_route_needs_a_sign_in(client, method, path):
    url = path.format(slug="s", attempt_id="00000000-0000-0000-0000-000000000000")
    assert (await client.request(method, url)).status_code == 401


def test_every_public_route_still_exists():
    assert PUBLIC <= {path for _, path in ROUTES}


@pytest.fixture
def tortoise(tmp_path):
    copy = tmp_path / "backend"
    skip = shutil.ignore_patterns(".*", "__pycache__", "tests")
    shutil.copytree(BACKEND, copy, ignore=skip)
    env = os.environ | {"DATABASE_URL": f"sqlite://{tmp_path}/test.db"}

    def tortoise(*command):
        tool = Path(sys.executable).with_name("tortoise")
        result = subprocess.run(
            [tool, *command],
            cwd=copy,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stdout
        return result.stdout

    return tortoise


def test_migrations_match_the_models(tortoise):
    tortoise("migrate")
    result = tortoise("makemigrations")
    assert "No changes detected" in result, result


@pytest.fixture
def old_scenes(tortoise, tmp_path):
    user, first, second = (str(UUID(int=n)) for n in range(3))
    now = "2026-01-01 00:00:00"

    def old_scenes(version, change=""):
        tortoise("migrate", "models", "0015_drop_duration")
        with sqlite3.connect(tmp_path / "test.db") as db:
            db.execute("INSERT INTO users (id, google_id, created_at, updated_at) VALUES (?, '1', ?, ?)", (user, now, now))
            for name, title, difficulty in [(first, "One", "easy"), (second, "Two", "hard")]:
                db.execute(
                    "INSERT INTO scenarios (id, slug, title, difficulty, prompt, private, deleted, created_at, updated_at)"
                    " VALUES (?, ?, ?, ?, ?, 0, 0, ?, ?)",
                    (name, name, title, difficulty, f"आग {title}", now, now),
                )
                db.execute(
                    "INSERT INTO attempts (id, user_id, scenario_id, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                    (name, user, name, now, now),
                )
        tortoise("migrate", "models", version)
        with sqlite3.connect(tmp_path / "test.db") as db:
            db.execute(change)
        tortoise("migrate")
        with sqlite3.connect(tmp_path / "test.db") as db:
            return [json.loads(scene) for scene, in db.execute("SELECT scene FROM attempts ORDER BY id")]

    return old_scenes


def test_old_attempts_get_the_scene_of_their_own_scenario(old_scenes):
    assert old_scenes("0015_drop_duration") == [
        {"title": "One", "difficulty": "easy", "prompt": "आग One"},
        {"title": "Two", "difficulty": "hard", "prompt": "आग Two"},
    ]


def test_old_attempts_keep_the_prompt_they_were_played_with(old_scenes):
    scenes = old_scenes("0016_attempt_prompt", "UPDATE scenarios SET prompt = 'edited'")
    assert [scene["prompt"] for scene in scenes] == ["आग One", "आग Two"]
