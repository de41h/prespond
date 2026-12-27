import os

os.environ["DATABASE_URL"] = "sqlite://:memory:"
os.environ["SESSION_SECRET"] = "test" * 8
os.environ["GOOGLE_CLIENT_ID"] = "test-client"
os.environ["GOOGLE_CLIENT_SECRET"] = "test-secret"
os.environ["GOOGLE_REDIRECT_URI"] = "https://test/api/auth/google/callback"
os.environ["SARVAM_API_KEY"] = "test-key"
os.environ["USER_MINUTES"] = "20"
os.environ["SITE_MINUTES"] = "120"

import pytest
from httpx2 import ASGITransport, AsyncClient
from tortoise import Tortoise

from handlers.auth import get_current_user
from main import app
from models import Attempt, Difficulty, Scenario, Scene, User

SCENE = Scene(title="T", difficulty=Difficulty.EASY, prompt="secret")


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def db():
    await Tortoise.init(db_url="sqlite://:memory:", modules={"models": ["models"]})
    await Tortoise.generate_schemas()
    yield
    await Tortoise.close_connections()


@pytest.fixture
async def client(db):
    transport = ASGITransport(app)
    async with AsyncClient(transport=transport, base_url="https://test") as client:
        yield client


@pytest.fixture
def sign_in(monkeypatch):
    def sign_in(user):
        monkeypatch.setitem(app.dependency_overrides, get_current_user, lambda: user)

    return sign_in


@pytest.fixture
async def user(db):
    return await User.create(google_id="1")


@pytest.fixture
async def other(db):
    return await User.create(google_id="2")


@pytest.fixture
async def scenario(db):
    return await Scenario.create(
        slug="s", title="T", difficulty="easy", prompt="secret", private=False
    )


@pytest.fixture
def scene():
    return SCENE


@pytest.fixture
async def attempt(user, scenario):
    return await Attempt.create(user=user, scenario=scenario, scene=SCENE)
