from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketDenialResponse
from tortoise import Tortoise

import main
from models import Attempt, Message, Scenario, Transcript, User
from pipe import caller
from pipe.languages import LANGUAGES
from settings import settings

SILENCE = Transcript(messages=[])
SAID = Transcript(messages=[Message(role="user", content="112, where are you?")])


@pytest.fixture
def server(monkeypatch):
    config = {
        "connections": {"default": "sqlite://:memory:"},
        "apps": {"models": {"models": ["models"]}},
    }
    monkeypatch.setattr(main, "TORTOISE_ORM", config)
    monkeypatch.setattr(main, "load_data", Tortoise.generate_schemas)
    with TestClient(main.app, base_url="https://test") as server:
        yield server


@pytest.fixture
def user(server):
    async def create():
        return await User.create(google_id="1")

    return server.portal.call(create)


@pytest.fixture
def other(server):
    async def create():
        return await User.create(google_id="2")

    return server.portal.call(create)


@pytest.fixture
def attempt(server, user):
    async def create():
        scenario = await Scenario.create(
            slug="s", title="T", difficulty="easy", prompt="secret"
        )
        return await Attempt.create(user=user, scenario=scenario)

    return server.portal.call(create)


@pytest.fixture
def fake(monkeypatch):
    fake = SimpleNamespace(transcript=SAID, error=None, calls=[])

    async def run_call(transport, scene, difficulty, language, max_seconds):
        fake.calls.append((scene, difficulty, language, max_seconds))
        if fake.error:
            raise fake.error
        await transport.close()
        return fake.transcript

    monkeypatch.setattr(caller, "run_call", run_call)
    monkeypatch.setattr(caller, "make_transport", lambda websocket: websocket)
    return fake


@pytest.fixture
def call(server, attempt, fake):
    def call(params="", attempt_id=attempt.id):
        try:
            url = f"/api/attempts/{attempt_id}/call{params}"
            with server.websocket_connect(url) as websocket:
                assert websocket.receive()["type"] == "websocket.close"
        except WebSocketDenialResponse as refusal:
            return refusal.status_code

    return call


@pytest.fixture
def reload(server, attempt):
    def reload():
        server.portal.call(attempt.refresh_from_db)
        return attempt

    return reload


def test_visitors_cannot_call(call, fake):
    assert call() == 401
    assert fake.calls == []


def test_others_cannot_call(call, fake, reload, sign_in, other):
    sign_in(other)
    assert call() == 409
    assert fake.calls == [] and not reload().started_at


def test_unknown_attempt_cannot_be_called(call, fake, sign_in, user):
    sign_in(user)
    assert call(attempt_id=uuid4()) == 409
    assert fake.calls == []


def test_unknown_language_does_not_use_up_the_attempt(
    call, fake, reload, sign_in, user
):
    sign_in(user)
    assert call("?language=xx") == 422
    assert fake.calls == [] and not reload().started_at


def test_no_minutes_left(call, fake, sign_in, user, monkeypatch):
    monkeypatch.setattr(settings, "user_minutes", 0)
    sign_in(user)
    assert call() == 429
    assert fake.calls == []


def test_call_is_saved_and_cannot_be_repeated(
    call, fake, reload, sign_in, user, monkeypatch
):
    monkeypatch.setattr(settings, "user_minutes", 1)
    sign_in(user)
    assert call("?language=ta-IN") is None
    assert fake.calls == [("secret", "easy", "ta-IN", 60)]
    saved = reload()
    assert saved.transcript == SAID
    assert saved.started_at < saved.ended_at <= datetime.now(UTC)
    assert call() == 409
    assert len(fake.calls) == 1


def test_every_language_can_be_called_and_silence_allows_a_retry(
    call, fake, reload, sign_in, user
):
    sign_in(user)
    fake.transcript = SILENCE
    for language in LANGUAGES:
        assert call(f"?language={language}") is None
    assert [language for _, _, language, _ in fake.calls] == list(LANGUAGES)
    saved = reload()
    assert not (saved.started_at or saved.ended_at or saved.transcript)


def test_language_defaults_to_english(call, fake, sign_in, user):
    sign_in(user)
    call()
    assert fake.calls[0][2] == "en-IN"


def test_crashed_call_can_be_tried_again(call, fake, reload, sign_in, user):
    sign_in(user)
    fake.error = RuntimeError("no")
    with pytest.raises(RuntimeError):
        call()
    saved = reload()
    assert not (saved.started_at or saved.ended_at or saved.transcript)
    fake.error = None
    assert call() is None
    saved = reload()
    assert saved.transcript == SAID and saved.ended_at
