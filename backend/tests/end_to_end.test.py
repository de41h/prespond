import asyncio
import json
import os
import subprocess
import sys
import time
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from http.cookiejar import CookieJar, DefaultCookiePolicy
from importlib import reload
from pathlib import Path
from shutil import copyfile
from socket import SHUT_RDWR
from threading import Event, Thread
from types import SimpleNamespace
from urllib.parse import parse_qsl

import httpx2
import pytest
import uvicorn
from fastapi import FastAPI, HTTPException, Request, WebSocket
from fastapi.responses import RedirectResponse, StreamingResponse
from joserfc import jwt
from joserfc.jwk import RSAKey
from pipecat.frames.protobufs.frames_pb2 import (
    Frame,  # pyright: ignore[reportAttributeAccessIssue]
)
from pipecat.services import websocket_service
from pipecat.services.sarvam.llm import SarvamLLMService
from sarvamai.core import http_client
from sarvamai.environment import SarvamAIEnvironment
from starlette.websockets import WebSocketDisconnect
from websockets.exceptions import ConnectionClosed, InvalidStatus
from websockets.sync.client import connect

import main
from handlers import calls, sarvam, scenarios
from handlers.auth import oauth
from handlers.grading import CHECKLIST
from pipe import caller
from pipe.languages import LANGUAGES
from settings import settings

BACKEND = Path(__file__).parents[1]
ATTEMPTS = "/api/attempts"
SCENARIOS = "/api/scenarios"
SCENE = {"slug": "fire", "title": "Kitchen fire", "difficulty": "easy", "prompt": "Fire!"}
OWN = {"title": "Gas leak", "difficulty": "hard", "prompt": "It smells of gas."}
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
KEY = RSAKey.generate_key(2048, {"kid": "1"})
WRONG_KEY = RSAKey.generate_key(2048, {"kid": "1"})


def make_world():
    app = FastAPI()
    world = app.state
    world.google = SimpleNamespace(sub="", key=KEY, claims={}, denied=False)
    world.nonces = {}
    world.says = [HELP["content"], TEMPLE["content"], None]
    world.hears = [WHERE["content"], BYE["content"]]
    world.level = 5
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

    @app.get("/google")
    async def metadata(request: Request):
        url = str(request.base_url).rstrip("/")
        return {
            "issuer": url,
            "authorization_endpoint": f"{url}/authorize",
            "token_endpoint": f"{url}/token",
            "jwks_uri": f"{url}/keys",
            "id_token_signing_alg_values_supported": ["RS256"],
        }

    @app.get("/keys")
    async def keys():
        return {"keys": [KEY.as_dict(private=False)]}

    @app.get("/authorize")
    async def authorize(redirect_uri: str, state: str, nonce: str):
        world.nonces[world.google.sub] = nonce
        answer = f"code={world.google.sub}"
        if world.google.denied:
            answer = "error=access_denied"
        return RedirectResponse(f"{redirect_uri}?{answer}&state={state}", 302)

    @app.post("/token")
    async def token(request: Request):
        form = dict(parse_qsl((await request.body()).decode()))
        assert form["redirect_uri"] == settings.google_redirect_uri
        login = b64encode(b"test-client:test-secret").decode()
        assert request.headers["authorization"] == f"Basic {login}"
        now = int(time.time())
        claims = {
            "iss": str(request.base_url).rstrip("/"),
            "aud": "test-client",
            "sub": form["code"],
            "nonce": world.nonces.pop(form["code"]),
            "iat": now,
            "exp": now + 60,
        }
        header = {"alg": "RS256", "kid": "1"}
        signed = jwt.encode(header, claims | world.google.claims, world.google.key)
        return {"access_token": "x", "token_type": "Bearer", "id_token": signed}

    @app.post("/v2/systemone")
    async def prism(request: Request):
        body = await request.json()
        receive(request, "prism", body)
        await asyncio.sleep(world.delay)
        chances = {str(n): 0.8 if n == world.level - 1 else 0.05 for n in range(5)}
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
    data.mkdir()
    (data / "fire.json").write_text(json.dumps(SCENE))
    http, ws = f"http://{world.host}", f"ws://{world.host}"
    config = main.TORTOISE_ORM | {"connections": {"default": f"sqlite://{database}"}}
    listen = caller.SarvamRealtimeSTTService.__init__.__kwdefaults__
    speak = caller.SarvamTTSService.__init__.__kwdefaults__
    monkeypatch.setattr(main, "TORTOISE_ORM", config)
    monkeypatch.setattr(scenarios, "BUILT_IN", data)
    monkeypatch.setattr(oauth.google, "server_metadata", {})
    monkeypatch.setattr(oauth.google, "_server_metadata_url", f"{http}/google")
    monkeypatch.setattr(SarvamAIEnvironment.PRODUCTION, "base", http)
    monkeypatch.setattr(SarvamLLMService, "_DEFAULT_BASE_URL", http)
    monkeypatch.setitem(listen, "base_url", f"{ws}/speech-to-text-realtime/ws")
    monkeypatch.setitem(speak, "url", f"{ws}/text-to-speech/ws")

    @contextmanager
    def start():
        reload(sarvam)
        with serve(main.app) as host:
            callback = f"http://{host}/api/auth/google/callback"
            monkeypatch.setattr(settings, "google_redirect_uri", callback)
            yield host

    return start


@pytest.fixture
def host(start):
    with start() as host:
        yield host


@pytest.fixture
def visit():
    browsers = []

    def visit(host):
        policy = DefaultCookiePolicy(secure_protocols=("http", "https"))
        cookies = CookieJar(policy)
        browser = httpx2.Client(base_url=f"http://{host}", cookies=cookies, timeout=20)
        browsers.append(browser)
        return browser

    yield visit
    for browser in browsers:
        browser.close()


@pytest.fixture
def sign_in(world, visit, host):
    def sign_in(name):
        world.google.sub = name
        browser = visit(host)
        landed = browser.get("/api/auth/google", follow_redirects=True)
        assert landed.url.path == "/"
        assert browser.get("/api/auth/me").status_code == 200
        return browser

    return sign_in


@pytest.fixture
def asha(sign_in):
    return sign_in("asha")


def new_attempt(browser, slug="fire"):
    created = browser.post(ATTEMPTS, params={"scenario": slug})
    assert created.status_code == 201
    return created.json()["id"]


def dial(browser, attempt, language="en-IN"):
    url = f"{browser.base_url}".replace("http", "ws").rstrip("/")
    cookie = "; ".join(f"{name}={value}" for name, value in browser.cookies.items())
    return connect(
        f"{url}{ATTEMPTS}/{attempt}/call?language={language}",
        additional_headers={"Cookie": cookie},
        max_queue=None,
    )


def refusal(browser, attempt, language="en-IN"):
    with pytest.raises(InvalidStatus) as refused, dial(browser, attempt, language):
        pass
    return refused.value.response.status_code


def hear(phone):
    heard = 0
    while heard < LOUD.count(b"\x10"):
        heard += Frame.FromString(phone.recv(timeout=5)).audio.audio.count(b"\x10")
    time.sleep(0.2)


def say(phone, *sounds):
    for sound in sounds or (LOUD, QUIET):
        frame = Frame()
        frame.audio.audio = sound
        frame.audio.sample_rate, frame.audio.num_channels = 16000, 1
        phone.send(frame.SerializeToString())
        time.sleep(0.2)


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


def look(browser, attempt):
    def check():
        seen = browser.get(f"{ATTEMPTS}/{attempt}").json()
        return seen["transcript"] and seen

    return wait_until(check)


def finish_call(browser, attempt):
    with dial(browser, attempt) as phone:
        hear(phone)
        say(phone)
        hear(phone)
        say(phone)
        wait_for_hang_up(phone)
    return look(browser, attempt)


def grade(browser, attempt):
    return browser.post(f"{ATTEMPTS}/{attempt}/grade")


def sent(world, part):
    return [body for name, body in world.sent if name == part]


def test_whole_practice(world, asha):
    listed = asha.get(SCENARIOS).json()["items"]
    assert [item["slug"] for item in listed] == ["fire"]
    attempt = new_attempt(asha)
    assert grade(asha, attempt).status_code == 409

    said = [HELP, WHERE, TEMPLE, BYE]
    seen = finish_call(asha, attempt)
    assert seen["transcript"] == {"messages": said}
    assert seen["scenario"]["prompt"] is seen["grade"] is seen["feedback"] is None
    assert refusal(asha, attempt) == 409

    graded = grade(asha, attempt)
    assert graded.status_code == 200
    unquoted = {"quote": None, "text": "Ask for a name"}
    assert graded.json() == {
        "scenario": {"slug": "fire", "title": "Kitchen fire", "prompt": "Fire!"},
        "transcript": {"messages": said},
        "grade": {"checklist": dict.fromkeys(CHECKLIST, 5), "score": 100},
        "feedback": FEEDBACK | {"bad": [unquoted]},
    }
    assert look(asha, attempt) == graded.json()
    assert asha.get(ATTEMPTS).json()["items"][0]["score"] == 100
    scene = asha.get(f"{SCENARIOS}/fire").json()
    assert (scene["players"], scene["average_score"]) == (1, 100)
    assert scene["prompt"] == "Fire!"

    assert "Fire!" in sent(world, "talk")[0]["messages"][0]["content"]
    assert sent(world, "prism")[0]["state"]["transcript"] == said
    told = json.loads(sent(world, "feedback")[0]["messages"][1]["content"])
    assert told["transcript"] == said

    assert asha.post("/api/auth/logout").status_code == 204
    assert asha.get(f"{ATTEMPTS}/{attempt}").status_code == 401
    assert refusal(asha, attempt) == 401


def test_every_language_reaches_sarvam(world, asha):
    for language, (name, voice) in LANGUAGES.items():
        world.says, world.sent = [HELP["content"]], []
        attempt = new_attempt(asha)
        with dial(asha, attempt, language) as phone:
            hear(phone)
        assert look(asha, attempt)["transcript"] == {"messages": [HELP]}
        listens, speaks = sent(world, "listen")[0], sent(world, "config")[0]
        spoken = "od-IN" if language == "or-IN" else language
        assert listens["language_code"] == language
        assert speaks["target_language_code"] == spoken
        assert speaks["speaker"] == voice
        assert (listens["stream_type"], listens["silence_duration_ms"]) == ("fast", "500")
        assert speaks["min_buffer_size"] == 30
        assert listens["model"] == "saaras:v4"
        assert speaks["model"] == "bulbul:v4-flash"
        assert f"Speak {name}" in sent(world, "talk")[0]["messages"][0]["content"]


def test_hanging_up_midway_keeps_what_was_said(asha):
    attempt = new_attempt(asha)
    with dial(asha, attempt) as phone:
        hear(phone)
        say(phone)
        hear(phone)
    assert look(asha, attempt)["transcript"] == {"messages": [HELP, WHERE, TEMPLE]}
    assert grade(asha, attempt).status_code == 200


def test_long_call_is_cut_off_and_kept(asha, monkeypatch):
    monkeypatch.setattr(calls, "MAX_CALL", calls.timedelta(seconds=2))
    monkeypatch.setattr(calls, "MIN_CALL", calls.timedelta())
    attempt = new_attempt(asha)
    with dial(asha, attempt) as phone:
        hear(phone)
        wait_for_hang_up(phone)
    assert look(asha, attempt)["transcript"] == {"messages": [HELP]}
    assert grade(asha, attempt).status_code == 200


def test_attempt_is_busy_during_its_call(asha):
    attempt = new_attempt(asha)
    with dial(asha, attempt) as phone:
        hear(phone)
        assert refusal(asha, attempt) == 409
        assert grade(asha, attempt).status_code == 503
    look(asha, attempt)
    assert grade(asha, attempt).status_code == 200


def test_refused_calls_leave_the_attempt_usable(world, asha, sign_in, visit, host):
    attempt = new_attempt(asha)
    assert refusal(visit(host), attempt) == 401
    assert refusal(sign_in("ravi"), attempt) == 409
    assert refusal(asha, attempt, "xx") == 422
    assert refusal(asha, "x") == 403
    assert world.sent == []
    assert finish_call(asha, attempt)["transcript"]


@pytest.mark.parametrize("status", [401, 402, 500])
@pytest.mark.parametrize("part", ["listen", "speak", "talk"])
def test_call_that_breaks_ends_and_can_be_retried(
    world, asha, monkeypatch, part, status
):
    monkeypatch.setattr(websocket_service, "exponential_backoff_time", lambda *_, **__: 0)
    world.down[part] = [status] * 99
    attempt = new_attempt(asha)
    with dial(asha, attempt) as phone:
        wait_for_hang_up(phone)
    wait_until(lambda: grade(asha, attempt).status_code == 409)
    world.down.clear()
    world.says = [HELP["content"]]
    with dial(asha, attempt) as phone:
        hear(phone)
    assert look(asha, attempt)["transcript"] == {"messages": [HELP]}


@pytest.mark.parametrize("refusals", [0, 1])
def test_operator_can_talk_over_the_caller(world, asha, refusals):
    world.sound = LOUD * 100
    attempt = new_attempt(asha)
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
    assert look(asha, attempt)["transcript"] == {"messages": [HELP, WHERE, TEMPLE]}


def test_used_up_minutes_stop_everything_but_grading(asha, monkeypatch):
    done, unused = new_attempt(asha), new_attempt(asha)
    finish_call(asha, done)
    monkeypatch.setattr(settings, "user_minutes", 0)
    assert asha.post(ATTEMPTS).status_code == 429
    assert refusal(asha, unused) == 429
    assert grade(asha, done).status_code == 200


def test_grading_survives_a_blip_and_an_outage(world, asha, monkeypatch):
    monkeypatch.setattr(http_client, "_retry_timeout", lambda **_: 0)
    attempt = new_attempt(asha)
    finish_call(asha, attempt)
    world.down["prism"] = [500] * 99
    assert grade(asha, attempt).status_code == 502
    world.down = {"prism": [500], "feedback": [500] * 99}
    assert grade(asha, attempt).status_code == 502
    assert look(asha, attempt)["grade"]["score"] == 100
    asked = len(sent(world, "prism"))
    world.down.clear()
    assert grade(asha, attempt).json()["feedback"]
    assert len(sent(world, "prism")) == asked


def test_grading_at_the_same_time_pays_once(world, asha):
    attempt = new_attempt(asha)
    finish_call(asha, attempt)
    world.delay = 0.5
    with ThreadPoolExecutor() as pool:
        replies = pool.map(lambda _: grade(asha, attempt).status_code, range(5))
    assert sorted(replies) == [200, 503, 503, 503, 503]
    assert len(sent(world, "prism")) == len(sent(world, "feedback")) == 1


def test_own_scenario_from_private_to_deleted(world, asha, sign_in):
    ravi = sign_in("ravi")
    slug = asha.post(SCENARIOS, json=OWN).json()["slug"]
    url, play = f"{SCENARIOS}/{slug}", {"scenario": slug}
    assert ravi.get(url).status_code == 404
    assert ravi.post(ATTEMPTS, params=play).status_code == 404
    assert asha.put(url, json=OWN | {"private": False}).status_code == 204
    assert ravi.get(url).json()["prompt"] is None
    assert ravi.put(url, json=OWN).status_code == 403
    assert ravi.delete(url).status_code == 403

    attempt = new_attempt(ravi, slug)
    finish_call(ravi, attempt)
    prompt = sent(world, "talk")[0]["messages"][0]["content"]
    assert OWN["prompt"] in prompt and "# Difficulty: hard" in prompt
    world.level = 1
    assert grade(ravi, attempt).json()["grade"]["score"] == 0
    assert ravi.get(url).json()["prompt"] == OWN["prompt"]
    assert asha.get(url).json()["average_score"] == 0

    assert asha.get(f"{ATTEMPTS}/{attempt}").status_code == 404
    assert grade(asha, attempt).status_code == 404
    assert asha.get(ATTEMPTS).json()["total"] == 0

    assert asha.delete(url).status_code == 204
    assert ravi.get(url).status_code == 404
    assert look(ravi, attempt)["scenario"]["title"] == OWN["title"]


@pytest.mark.parametrize(
    ("change", "status"),
    [
        ({"denied": True}, 404),
        ({"key": WRONG_KEY}, 400),
        ({"claims": {"nonce": "x"}}, 400),
        ({"claims": {"aud": "x"}}, 400),
        ({"claims": {"iss": "x"}}, 400),
        ({"claims": {"exp": 1}}, 400),
    ],
    ids=["denied", "wrong key", "replayed", "other app", "other issuer", "expired"],
)
def test_bad_google_answers_sign_nobody_in(world, visit, host, change, status):
    world.google.sub = "asha"
    vars(world.google).update(change)
    browser = visit(host)
    landed = browser.get("/api/auth/google", follow_redirects=True)
    assert landed.status_code == status
    assert browser.get("/api/auth/me").status_code == 401


def test_everything_survives_a_restart(world, start, visit):
    world.google.sub = "asha"
    with start() as host:
        first = visit(host)
        first.get("/api/auth/google", follow_redirects=True)
        me = first.get("/api/auth/me").json()
        slug = first.post(SCENARIOS, json=OWN).json()["slug"]
        attempt = new_attempt(first)
        finish_call(first, attempt)
    with start() as host:
        second = visit(host)
        second.cookies.set("session", first.cookies["session"])
        assert second.get("/api/auth/me").json() == me
        listed = second.get(SCENARIOS).json()["items"]
        assert [item["slug"] for item in listed] == [slug, "fire"]
        assert grade(second, attempt).json()["grade"]["score"] == 100
        second.get("/api/auth/google", follow_redirects=True)
        assert second.get("/api/auth/me").json() == me


def test_signing_in_link_works_only_once(world, visit, host):
    world.google.sub = "asha"
    browser = visit(host)
    landed = browser.get("/api/auth/google", follow_redirects=True)
    used = landed.history[-1].url
    assert used.path == "/api/auth/google/callback"
    assert browser.get(used).status_code == 400
    assert visit(host).get(used).status_code == 400
    assert browser.get("/api/auth/me").status_code == 200


def test_people_calling_at_once_are_kept_apart(world, asha, sign_in):
    ravi = sign_in("ravi")
    world.says, world.hears = ["A1", "R1", "A2", "R2"], ["A?", "R?"]
    first, second = new_attempt(asha), new_attempt(ravi)
    with dial(asha, first) as one:
        hear(one)
        with dial(ravi, second) as two:
            hear(two)
            for phone in (one, two):
                say(phone)
                hear(phone)
    for browser, attempt, name in [(asha, first, "A"), (ravi, second, "R")]:
        said = look(browser, attempt)["transcript"]["messages"]
        assert [m["content"] for m in said] == [f"{name}1", f"{name}?", f"{name}2"]


@pytest.mark.parametrize("junk", [b"junk", b""], ids=str)
def test_junk_does_not_break_a_call(asha, junk):
    attempt = new_attempt(asha)
    with dial(asha, attempt) as phone:
        hear(phone)
        phone.send(junk)
        say(phone, b"\x10", b"")
        say(phone)
        hear(phone)
    assert look(asha, attempt)["transcript"] == {"messages": [HELP, WHERE, TEMPLE]}


def test_last_words_before_hanging_up_are_kept(asha):
    attempt = new_attempt(asha)
    with dial(asha, attempt) as phone:
        hear(phone)
        say(phone, LOUD)
    said = look(asha, attempt)["transcript"]["messages"]
    assert said[:2] == [HELP, WHERE]


def test_text_instead_of_audio_ends_the_call_but_keeps_it(asha):
    attempt = new_attempt(asha)
    with dial(asha, attempt) as phone:
        hear(phone)
        phone.send("text")
        wait_for_hang_up(phone)
    assert look(asha, attempt)["transcript"] == {"messages": [HELP]}


def test_lost_connection_keeps_what_was_said(asha):
    attempt = new_attempt(asha)
    with dial(asha, attempt) as phone:
        hear(phone)
        phone.socket.shutdown(SHUT_RDWR)
    assert look(asha, attempt)["transcript"] == {"messages": [HELP]}


@pytest.mark.parametrize("part", ["listen", "speak"])
def test_call_carries_on_after_sarvam_drops_it(world, asha, part):
    world.drop = part
    attempt = new_attempt(asha)
    with dial(asha, attempt) as phone:
        hear(phone)
        say(phone, QUIET)
        wait_until(lambda: len(sent(world, part)) == 2)
        say(phone)
        hear(phone)
    assert look(asha, attempt)["transcript"] == {"messages": [HELP, WHERE, TEMPLE]}


def test_shutting_down_mid_call_keeps_what_was_said(world, start, visit):
    world.google.sub = "asha"
    with ExitStack() as stack:
        with start() as host:
            first = visit(host)
            first.get("/api/auth/google", follow_redirects=True)
            attempt = new_attempt(first)
            phone = stack.enter_context(dial(first, attempt))
            hear(phone)
        wait_for_hang_up(phone)
    with start() as host:
        second = visit(host)
        second.cookies.set("session", first.cookies["session"])
        assert look(second, attempt)["transcript"] == {"messages": [HELP]}


def test_leaving_while_grading_still_pays_once(world, asha):
    attempt = new_attempt(asha)
    finish_call(asha, attempt)
    world.delay = 0.5
    with pytest.raises(httpx2.ReadTimeout):
        asha.post(f"{ATTEMPTS}/{attempt}/grade", timeout=0.2)
    wait_until(lambda: grade(asha, attempt).status_code == 200)
    assert len(sent(world, "prism")) == len(sent(world, "feedback")) == 1


def test_indian_scripts_survive_the_whole_trip(world, asha):
    cry, where = "मदद! आग लगी है 🔥", "आप कहाँ हैं?"
    world.says, world.hears = [cry, TEMPLE["content"]], [where]
    title = "ஆபத்து"
    slug = asha.post(SCENARIOS, json=OWN | {"title": title, "prompt": cry}).json()["slug"]
    attempt = new_attempt(asha, slug)
    with dial(asha, attempt, "hi-IN") as phone:
        hear(phone)
        say(phone)
        hear(phone)
    seen = look(asha, attempt)
    assert [m["content"] for m in seen["transcript"]["messages"]][:2] == [cry, where]
    assert seen["scenario"]["title"] == title
    assert cry in sent(world, "talk")[0]["messages"][0]["content"]
    assert grade(asha, attempt).json()["scenario"]["prompt"] == cry
    assert where in sent(world, "feedback")[0]["messages"][1]["content"]


@pytest.mark.parametrize(
    "body",
    [b"", b"{", b"[]", b"null", b"\xff"],
    ids=["empty", "broken", "list", "null", "not text"],
)
def test_unreadable_scenarios_are_refused(asha, body):
    kind = {"Content-Type": "application/json"}
    assert asha.post(SCENARIOS, content=body, headers=kind).status_code >= 400
    assert asha.get(SCENARIOS).json()["total"] == 1


@pytest.mark.parametrize("field", ["title", "prompt"])
def test_text_that_cannot_be_stored_is_refused(asha, field):
    body = json.dumps(OWN | {field: "a\0b"}).encode()
    kind = {"Content-Type": "application/json"}
    reply = asha.post(SCENARIOS, content=body, headers=kind)
    assert reply.status_code == 422
    assert reply.headers["content-type"] == "application/json"
    assert reply.json()["detail"][0]["loc"] == ["body", field]
    assert asha.get(SCENARIOS).json()["total"] == 1


@pytest.mark.parametrize(
    ("method", "path", "status"),
    [
        ("GET", "/api/health", 200),
        ("GET", "/api/x", 404),
        ("DELETE", "/api/health", 405),
        ("GET", "/api/auth/logout", 405),
        ("GET", f"{SCENARIOS}/%00", 404),
        ("GET", f"{SCENARIOS}/..%2Fx", 404),
        ("GET", f"{SCENARIOS}/' OR 1=1", 404),
    ],
)
def test_odd_requests(asha, method, path, status):
    assert asha.request(method, path).status_code == status


def test_calling_at_once_cannot_beat_the_minutes(world, asha, monkeypatch):
    attempts = [new_attempt(asha) for _ in range(4)]
    monkeypatch.setattr(settings, "user_minutes", 1)
    refused = Event()

    def try_call(attempt):
        try:
            with dial(asha, attempt):
                assert refused.wait(10)
            return 101
        except InvalidStatus as error:
            refusals.append(error.response.status_code)
            if len(refusals) == 3:
                refused.set()
            return refusals[-1]

    refusals = []
    with ThreadPoolExecutor() as pool:
        assert sorted(pool.map(try_call, attempts)) == [101, 429, 429, 429]
