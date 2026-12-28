from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import WebSocket
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketDenialResponse
from starlette.websockets import WebSocketDisconnect
from tortoise import Tortoise

import main
from models import Attempt, Difficulty, Language, Message, Scenario, Scene, Transcript, User
from pipe import caller
from pipe.languages import LANGUAGES
from settings import settings

PLAYED = Scene(title="Played", difficulty=Difficulty.HARD, prompt="played")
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
        return await Attempt.create(user=user, scenario=scenario, scene=PLAYED)

    return server.portal.call(create)


@pytest.fixture
def fake(monkeypatch):
    fake = SimpleNamespace(transcript=SAID, said=[], error=None, calls=[])

    async def run_call(transport, scene, difficulty, language, max_seconds, save):
        fake.calls.append((scene, difficulty, language, max_seconds))
        for transcript in fake.said:
            await save(transcript)
            saved = await Attempt.get()
            assert saved.transcript == transcript and saved.started_at and not saved.ended_at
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


def test_attempt_id_must_be_real(call, fake, sign_in, user):
    sign_in(user)
    with pytest.raises(WebSocketDisconnect, check=lambda e: e.code == 1008):
        call(attempt_id="x")
    assert fake.calls == []


def test_unknown_language_does_not_use_up_the_attempt(
    call, fake, reload, sign_in, user
):
    sign_in(user)
    with pytest.raises(WebSocketDisconnect) as refusal:
        call("?language=xx")
    assert refusal.value.code == 1008
    assert fake.calls == [] and not reload().started_at


def test_no_minutes_left(call, fake, sign_in, user, monkeypatch):
    monkeypatch.setattr(settings, "user_minutes", 0)
    sign_in(user)
    assert call() == 429
    assert fake.calls == []


def test_call_gets_its_own_scene_and_the_time_left(call, fake, sign_in, user, monkeypatch):
    monkeypatch.setattr(settings, "user_minutes", 1)
    sign_in(user)
    assert call("?language=ta-IN") is None
    assert fake.calls == [("played", "hard", "ta-IN", 60)]


def test_call_is_saved(call, fake, reload, sign_in, user):
    sign_in(user)
    call()
    saved = reload()
    assert saved.transcript == SAID
    assert saved.started_at < saved.ended_at <= datetime.now(UTC)


def test_call_cannot_be_repeated(call, fake, sign_in, user):
    sign_in(user)
    call()
    assert call() == 409
    assert len(fake.calls) == 1


def test_every_language_has_a_voice():
    assert set(Language) == LANGUAGES.keys()


@pytest.mark.parametrize("language", Language)
def test_every_language_can_be_called(call, fake, reload, sign_in, user, language):
    sign_in(user)
    assert call(f"?language={language}") is None
    assert [call[2] for call in fake.calls] == [language]
    assert reload().language == language


def test_empty_call_can_be_tried_again(call, fake, reload, sign_in, user):
    sign_in(user)
    fake.transcript = SILENCE
    call()
    saved = reload()
    assert not (saved.started_at or saved.ended_at or saved.transcript)
    fake.transcript = SAID
    assert call() is None
    assert reload().transcript == SAID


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
    assert reload().transcript == SAID


def test_call_is_saved_as_it_runs(call, fake, reload, sign_in, user):
    sign_in(user)
    fake.said = [SAID, Transcript(messages=SAID.messages * 2)]
    fake.transcript = Transcript(messages=SAID.messages * 3)
    call()
    saved = reload()
    assert saved.transcript == fake.transcript and saved.ended_at


def test_crashed_call_keeps_what_was_saved(call, fake, reload, sign_in, user):
    sign_in(user)
    fake.said, fake.error = [SAID], RuntimeError("no")
    with pytest.raises(RuntimeError):
        call()
    saved = reload()
    assert saved.transcript == SAID and saved.started_at and saved.ended_at


def test_broken_call_can_be_tried_again_even_if_it_was_saved(call, fake, reload, sign_in, user):
    sign_in(user)
    fake.said, fake.transcript = [SAID], SILENCE
    call()
    saved = reload()
    assert not (saved.started_at or saved.ended_at or saved.transcript)


def test_late_last_save_does_not_wipe_the_grade(call, fake, reload, sign_in, user, monkeypatch):
    async def run_call(transport, *_):
        await transport.close()
        await Attempt.all().update(graded_at=datetime.now(UTC))
        return SAID

    sign_in(user)
    monkeypatch.setattr(caller, "run_call", run_call)
    call()
    assert reload().graded_at


def test_connection_lost_before_the_call_can_be_tried_again(
    call, fake, reload, sign_in, user, monkeypatch
):
    async def accept(self):
        raise RuntimeError("gone")

    sign_in(user)
    with monkeypatch.context() as broken, pytest.raises(RuntimeError):
        broken.setattr(WebSocket, "accept", accept)
        call()
    assert fake.calls == [] and not reload().started_at
    assert call() is None
