import asyncio
import json
import os
import sqlite3
import subprocess
import sys
import time
from base64 import b64encode
from contextlib import ExitStack, contextmanager
from importlib import reload
from pathlib import Path
from shutil import copyfile
from socket import SHUT_RDWR
from threading import Thread
from uuid import uuid7

import httpx2
import pytest
import uvicorn
from fastapi import FastAPI, HTTPException, Request, WebSocket
from fastapi.responses import StreamingResponse
from itsdangerous import TimestampSigner
from pipecat.frames.protobufs.frames_pb2 import (
    Frame,  # pyright: ignore[reportAttributeAccessIssue]
)
from pipecat.services import websocket_service
from pipecat.services.sarvam.llm import SarvamLLMService
from sarvamai.environment import SarvamAIEnvironment
from starlette.websockets import WebSocketDisconnect
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

import main
from handlers import calls, sarvam, scenarios
from pipe import caller
from pipe.languages import LANGUAGES
from settings import settings

BACKEND = Path(__file__).parents[1]
ATTEMPTS = "/api/attempts"
SCENE = {"slug": "fire", "title": "Kitchen fire", "difficulty": "easy", "prompt": "Fire!"}
USER = str(uuid7())
FEEDBACK = {
    "good": [{"quote": "Where are you?", "text": "Asked for the place"}],
    "bad": [{"quote": "Never said", "text": "Ask for a name"}],
    "tips": ["Slow down"],
}
HELP = {"role": "agent", "content": "Help, there's fire!"}
WHERE = {"role": "user", "content": "Where are you?"}
TEMPLE = {"role": "agent", "content": "Near the old temple."}
BYE = {"role": "user", "content": "Help is coming, goodbye."}
LOUD, QUIET = b"\x00\x10" * 1600, bytes(3200)


def make_world():
    app = FastAPI()
    world = app.state
    world.says = [HELP["content"], TEMPLE["content"], None]
    world.hears = [WHERE["content"], BYE["content"]]
    world.sound = LOUD
    world.down = {}
    world.sent = []
    world.delay = 0
    world.drop = None

    def receive(connection, part, body=None):
        assert connection.headers["api-subscription-key"] == "test-key"
        world.sent.append((part, body or dict(connection.query_params)))
        if world.down.get(part):
            raise HTTPException(world.down[part].pop())

    @app.post("/v2/systemone")
    async def prism(request: Request):
        body = await request.json()
        receive(request, "prism", body)
        await asyncio.sleep(world.delay)
        chances = {str(n): 0.8 if n == 4 else 0.05 for n in range(5)}
        answer = {"type": "score", "score": 1, "probabilities": chances}
        answer |= {"confidence": 0.5, "legend": dict.fromkeys(chances, "x")}
        return {
            "model": "sarvam-prism",
            "answers": dict.fromkeys(body["questions"], answer),
            "usage": {"input_tokens": 1, "output_tokens": 0},
        }

    @app.post("/v2/chat/completions")
    async def feedback(request: Request):
        receive(request, "feedback", await request.json())
        message = {"role": "assistant", "content": json.dumps(FEEDBACK)}
        choice = {"index": 0, "finish_reason": "stop", "message": message}
        body = {"id": "1", "object": "chat.completion", "created": 1}
        return body | {"model": "sarvam-105b", "choices": [choice]}

    @app.post("/v1/chat/completions")
    async def talk(request: Request):
        receive(request, "talk", await request.json())
        words = world.says.pop(0)
        function = {"name": "end_call", "arguments": "{}"}
        call = {"index": 0, "id": "1", "type": "function", "function": function}
        delta = {"content": words} if words else {"tool_calls": [call]}

        async def stream():
            for part, finish in [(delta, None), ({}, "stop" if words else "tool_calls")]:
                choice = {"index": 0, "delta": part, "finish_reason": finish}
                body = {"id": "1", "object": "chat.completion.chunk", "created": 1}
                body |= {"model": "sarvam-105b-conversations", "choices": [choice]}
                yield f"data: {json.dumps(body)}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(stream(), media_type="text/event-stream")

    @app.websocket("/speech-to-text-realtime/ws")
    async def listen(websocket: WebSocket):
        receive(websocket, "listen")
        await websocket.accept()
        await websocket.send_json({"event": "session.begin", "request_id": "1"})
        talking = False
        try:
            while True:
                message = await websocket.receive_json()
                if message["event"] != "audio_input":
                    continue
                if world.drop == "listen":
                    world.drop = None
                    return await websocket.close(1011)
                loud = bool(message["audio"].strip("A="))
                if loud and not talking:
                    await websocket.send_json({"event": "vad.speech_start"})
                if talking and not loud:
                    await websocket.send_json({"event": "vad.speech_end"})
                    heard = {"event": "transcript.final", "text": world.hears.pop(0)}
                    await websocket.send_json(heard)
                talking = loud
        except WebSocketDisconnect:
            pass

    @app.websocket("/text-to-speech/ws")
    async def speak(websocket: WebSocket):
        receive(websocket, "speak")
        await websocket.accept()
        try:
            while True:
                message = await websocket.receive_json()
                world.sent.append((message["type"], message.get("data")))
                if message["type"] == "flush":
                    audio = {"audio": b64encode(world.sound).decode()}
                    await websocket.send_json({"type": "audio", "data": audio})
                    final = {"event_type": "final"}
                    await websocket.send_json({"type": "event", "data": final})
                    if world.drop == "speak":
                        world.drop = None
                        return await websocket.close(1011)
        except WebSocketDisconnect:
            pass

    return app


@contextmanager
def serve(app):
    server = uvicorn.Server(uvicorn.Config(app, port=0, log_level="error"))
    thread = Thread(target=server.run)
    thread.start()
    try:
        while not server.started:
            assert thread.is_alive()
            time.sleep(0.01)
        port = server.servers[0].sockets[0].getsockname()[1]
        yield f"127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(10)
        assert not thread.is_alive()


@pytest.fixture(scope="module")
def migrated(tmp_path_factory):
    path = tmp_path_factory.mktemp("db") / "test.db"
    env = os.environ | {"DATABASE_URL": f"sqlite://{path}"}
    tool = Path(sys.executable).with_name("tortoise")
    subprocess.run([tool, "migrate"], cwd=BACKEND, env=env, check=True)
    return path


@pytest.fixture
def world():
    app = make_world()
    with serve(app) as app.state.host:
        yield app.state


@pytest.fixture
def start(world, migrated, tmp_path, monkeypatch):
    database, data = tmp_path / "test.db", tmp_path / "data"
    copyfile(migrated, database)
    with sqlite3.connect(database) as db:
        db.execute("INSERT INTO users (id, google_id, created_at, updated_at) VALUES (?, '1', '2026-01-01', '2026-01-01')", [USER])
    data.mkdir()
    (data / "fire.json").write_text(json.dumps(SCENE))
    http, ws = f"http://{world.host}", f"ws://{world.host}"
    config = main.TORTOISE_ORM | {"connections": {"default": f"sqlite://{database}"}}
    listen = caller.SarvamRealtimeSTTService.__init__.__kwdefaults__
    speak = caller.SarvamTTSService.__init__.__kwdefaults__
    monkeypatch.setattr(main, "TORTOISE_ORM", config)
    monkeypatch.setattr(scenarios, "BUILT_IN", data)
    monkeypatch.setattr(SarvamAIEnvironment.PRODUCTION, "base", http)
    monkeypatch.setattr(SarvamLLMService, "_DEFAULT_BASE_URL", http)
    monkeypatch.setitem(listen, "base_url", f"{ws}/speech-to-text-realtime/ws")
    monkeypatch.setitem(speak, "url", f"{ws}/text-to-speech/ws")

    @contextmanager
    def start():
        reload(sarvam)
        with serve(main.app) as host:
            yield host

    return start


def sign_in(host):
    user = b64encode(json.dumps({"user_id": USER}).encode())
    session = TimestampSigner(settings.session_secret).sign(user).decode()
    cookie = {"Cookie": f"session={session}"}
    return httpx2.Client(base_url=f"http://{host}", headers=cookie, timeout=20)


@pytest.fixture
def asha(start):
    with start() as host, sign_in(host) as browser:
        yield browser


def new_attempt(browser):
    created = browser.post(ATTEMPTS, params={"scenario": "fire"})
    assert created.status_code == 201
    return created.json()["id"]


@pytest.fixture
def attempt(asha):
    return new_attempt(asha)


def dial(browser, attempt, language="en-IN"):
    url = f"{browser.base_url}".replace("http", "ws").rstrip("/")
    return connect(
        f"{url}{ATTEMPTS}/{attempt}/call?language={language}",
        additional_headers={"Cookie": browser.headers["Cookie"]},
        max_queue=None,
    )


def hear(phone):
    heard = 0
    while heard < LOUD.count(b"\x10"):
        heard += Frame.FromString(phone.recv(timeout=5)).audio.audio.count(b"\x10")
    time.sleep(0.1)


def say(phone, *sounds):
    for sound in sounds or (LOUD, QUIET):
        frame = Frame()
        frame.audio.audio = sound
        frame.audio.sample_rate, frame.audio.num_channels = 16000, 1
        phone.send(frame.SerializeToString())
        time.sleep(0.1)


def wait_for_hang_up(phone):
    with pytest.raises(ConnectionClosed):
        while True:
            phone.recv(timeout=10)


def wait_until(check):
    deadline = time.monotonic() + 5
    while not (result := check()):
        assert time.monotonic() < deadline
        time.sleep(0.05)
    return result


def transcript(browser, attempt):
    def check():
        path = main.TORTOISE_ORM["connections"]["default"].removeprefix("sqlite://")
        with sqlite3.connect(path) as db:
            [ended] = db.execute("SELECT ended_at FROM attempts WHERE id = ?", [attempt]).fetchone()
        return ended and browser.get(f"{ATTEMPTS}/{attempt}").json()["transcript"]

    return wait_until(check)["messages"]


def grade(browser, attempt):
    return browser.post(f"{ATTEMPTS}/{attempt}/grade")


def sent(world, part):
    return [body for name, body in world.sent if name == part]


@pytest.fixture
def finished(asha, attempt):
    with dial(asha, attempt) as phone:
        hear(phone)
        say(phone)
        hear(phone)
        say(phone)
        wait_for_hang_up(phone)
    assert transcript(asha, attempt) == [HELP, WHERE, TEMPLE, BYE]
    return attempt


def test_finished_call_can_be_graded(asha, finished):
    graded = grade(asha, finished)
    assert graded.status_code == 200
    assert graded.json()["grade"]["score"] == 100


def test_leaving_while_grading_still_pays_once(world, asha, finished):
    world.delay = 0.4
    with pytest.raises(httpx2.ReadTimeout):
        asha.post(f"{ATTEMPTS}/{finished}/grade", timeout=0.1)
    wait_until(lambda: grade(asha, finished).status_code == 200)
    assert len(sent(world, "prism")) == len(sent(world, "feedback")) == 1


@pytest.fixture(params=[("en-IN", "en-IN"), ("or-IN", "od-IN")], ids=["English", "Odia"])
def spoken(request, world, asha, attempt):
    language, spoken = request.param
    with dial(asha, attempt, language) as phone:
        hear(phone)
    transcript(asha, attempt)
    return language, spoken


def test_sarvam_listens_in_the_right_language(world, spoken):
    [listens] = sent(world, "listen")
    assert (listens["language_code"], listens["model"]) == (spoken[0], "saaras:v4")
    assert (listens["stream_type"], listens["silence_duration_ms"], listens["prefix_padding_ms"]) == ("fast", "800", "500")


def test_sarvam_speaks_in_the_right_language(world, spoken):
    [speaks] = sent(world, "config")
    assert (speaks["target_language_code"], speaks["speaker"]) == (spoken[1], LANGUAGES[spoken[0]][1])
    assert speaks["min_buffer_size"] == 30
    assert sent(world, "speak")[0]["model"] == "bulbul:v4-flash"


def test_sarvam_gets_the_scene_and_the_hang_up_tool(world, spoken):
    [talks] = sent(world, "talk")
    assert talks["model"] == "sarvam-105b-conversations"
    assert SCENE["prompt"] in talks["messages"][0]["content"]
    [tool] = talks["tools"]
    assert (tool["function"]["name"], tool["function"]["description"]) == ("end_call", caller.end_call.__doc__)


def test_hanging_up_midway_keeps_what_was_said(asha, attempt):
    with dial(asha, attempt) as phone:
        hear(phone)
        say(phone)
        hear(phone)
    assert transcript(asha, attempt) == [HELP, WHERE, TEMPLE]


def test_last_words_before_hanging_up_are_kept(asha, attempt):
    with dial(asha, attempt) as phone:
        hear(phone)
        say(phone, LOUD)
    assert transcript(asha, attempt)[:2] == [HELP, WHERE]


def test_lost_connection_keeps_what_was_said(asha, attempt):
    with dial(asha, attempt) as phone:
        hear(phone)
        phone.socket.shutdown(SHUT_RDWR)
    assert transcript(asha, attempt) == [HELP]


def test_long_call_is_cut_off_and_kept(asha, attempt, monkeypatch):
    monkeypatch.setattr(calls, "MAX_CALL", calls.timedelta(seconds=1))
    monkeypatch.setattr(calls, "MIN_CALL", calls.timedelta())
    with dial(asha, attempt) as phone:
        hear(phone)
        wait_for_hang_up(phone)
    assert transcript(asha, attempt) == [HELP]


@pytest.mark.parametrize(
    ("part", "status"),
    [("listen", 401), ("listen", 500), ("talk", 401), ("talk", 500), ("speak", 500)],
)
def test_call_that_breaks_ends_and_can_be_retried(
    world, asha, attempt, monkeypatch, part, status
):
    monkeypatch.setattr(websocket_service, "exponential_backoff_time", lambda *_, **__: 0)
    world.down[part] = [status] * 99
    with dial(asha, attempt) as phone:
        wait_for_hang_up(phone)
    wait_until(lambda: grade(asha, attempt).status_code == 409)
    world.down.clear()
    world.says = [HELP["content"]]
    with dial(asha, attempt) as phone:
        hear(phone)
    assert transcript(asha, attempt) == [HELP]


@pytest.mark.parametrize("part", ["listen", "speak"])
def test_call_carries_on_after_sarvam_drops_it(world, asha, attempt, part):
    world.drop = part
    with dial(asha, attempt) as phone:
        hear(phone)
        say(phone, QUIET)
        wait_until(lambda: len(sent(world, part)) == 2)
        say(phone)
        hear(phone)
    assert transcript(asha, attempt) == [HELP, WHERE, TEMPLE]


@pytest.mark.parametrize("refusals", [0, 1])
def test_operator_can_talk_over_the_caller(world, asha, attempt, refusals):
    world.sound = LOUD * 100
    with dial(asha, attempt) as phone:
        hear(phone)
        world.sound = LOUD
        world.down["speak"] = [503] * refusals
        started = time.monotonic()
        say(phone)
        while Frame.FromString(phone.recv(timeout=5)).WhichOneof("frame") == "audio":
            pass
        assert time.monotonic() - started < 3
        hear(phone)
    assert transcript(asha, attempt) == [HELP, WHERE, TEMPLE]


@pytest.mark.parametrize("junk", [b"junk", b""], ids=str)
def test_junk_does_not_break_a_call(asha, attempt, junk):
    with dial(asha, attempt) as phone:
        hear(phone)
        phone.send(junk)
        say(phone, b"\x10", b"")
        say(phone)
        hear(phone)
    assert transcript(asha, attempt) == [HELP, WHERE, TEMPLE]


def test_text_instead_of_audio_ends_the_call_but_keeps_it(asha, attempt):
    with dial(asha, attempt) as phone:
        hear(phone)
        phone.send("text")
        wait_for_hang_up(phone)
    assert transcript(asha, attempt) == [HELP]


def test_indian_scripts_survive_a_call(world, asha, attempt):
    cry, where = "मदद! आग लगी है 🔥", "आप कहाँ हैं?"
    world.says, world.hears = [cry, TEMPLE["content"]], [where]
    with dial(asha, attempt, "hi-IN") as phone:
        hear(phone)
        say(phone)
        hear(phone)
    assert [m["content"] for m in transcript(asha, attempt)] == [cry, where, TEMPLE["content"]]


def test_shutting_down_mid_call_keeps_what_was_said(start):
    with ExitStack() as stack:
        with start() as host, sign_in(host) as browser:
            attempt = new_attempt(browser)
            phone = stack.enter_context(dial(browser, attempt))
            hear(phone)
        wait_for_hang_up(phone)
    with start() as host, sign_in(host) as browser:
        assert transcript(browser, attempt) == [HELP]
