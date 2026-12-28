import json
import time
from base64 import b64decode, b64encode
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from urllib.parse import parse_qs, parse_qsl, urlsplit

import httpx2
import pytest
from authlib.integrations.starlette_client import OAuthError
from fastapi import HTTPException
from itsdangerous import TimestampSigner
from joserfc import jwt
from joserfc.jwk import RSAKey

from handlers import calls
from handlers.auth import oauth
from models import Attempt, Scenario, User, UserSettings
from settings import settings

CALLBACK = "/api/auth/google/callback"
ME = "/api/auth/me"
SETTINGS = "/api/auth/settings"
DEFAULTS = {"push_to_talk": False, "talk_key": "Space"}
GOOGLE = "https://accounts.google.com"
KEY = RSAKey.generate_key(2048, {"kid": "1"})
WRONG_KEY = RSAKey.generate_key(2048, {"kid": "1"})


@pytest.fixture
def google(monkeypatch):
    answer = SimpleNamespace(sub="1", error=None)

    async def authorize_access_token(request):
        if answer.error:
            raise OAuthError(error=answer.error)
        return {"userinfo": {"sub": answer.sub}}

    monkeypatch.setattr(oauth.google, "authorize_access_token", authorize_access_token)
    return answer


@pytest.fixture
def google_metadata(monkeypatch):
    async def load_server_metadata():
        return {"authorization_endpoint": "https://accounts.google.com/auth"}

    monkeypatch.setattr(oauth.google, "load_server_metadata", load_server_metadata)


def session(client):
    return json.loads(b64decode(client.cookies["session"].split(".")[0]))


def cookie(secret, user_id):
    data = b64encode(json.dumps({"user_id": str(user_id)}).encode())
    return {"Cookie": f"session={TimestampSigner(secret).sign(data).decode()}"}


async def test_login_asks_google_only_for_an_id(client, google_metadata):
    reply = await client.get("/api/auth/google")
    assert reply.status_code == 302
    asked = parse_qs(urlsplit(reply.headers["location"]).query)
    assert asked["scope"] == ["openid"]
    assert asked["redirect_uri"] == [settings.google_redirect_uri]
    assert asked["state"] and asked["nonce"]


async def test_signing_in_again_reuses_the_user(client, google):
    for _ in range(2):
        assert (await client.get(CALLBACK)).headers["location"] == "/"
    user = await User.get()
    assert user.google_id == "1"
    assert (await client.get(ME)).json() == {"id": str(user.id), "onboarded": False, "settings": DEFAULTS}


async def test_switching_accounts_switches_the_user(client, google):
    await client.get(CALLBACK)
    first = (await client.get(ME)).json()
    google.sub = "2"
    await client.get(CALLBACK)
    assert (await client.get(ME)).json() != first
    assert await User.all().count() == 2


async def test_signing_in_clears_the_old_session(client, google, google_metadata):
    await client.get("/api/auth/google")
    assert "user_id" not in session(client)
    await client.get(CALLBACK)
    assert session(client).keys() == {"user_id"}


async def test_onboarding_is_remembered_per_user(client, sign_in, user, other):
    sign_in(user)
    for _ in range(2):
        assert (await client.post("/api/auth/onboarded")).status_code == 204
    sign_in(await User.get(id=user.id))
    assert (await client.get(ME)).json()["onboarded"] is True
    sign_in(await User.get(id=other.id))
    assert (await client.get(ME)).json()["onboarded"] is False


async def test_settings_are_remembered_per_user(client, sign_in, user, other):
    sign_in(user)
    chosen = {"push_to_talk": True, "talk_key": "KeyV"}
    assert (await client.put(SETTINGS, json=chosen)).status_code == 204
    sign_in(await User.get(id=user.id))
    assert (await client.get(ME)).json()["settings"] == chosen
    sign_in(await User.get(id=other.id))
    assert (await client.get(ME)).json()["settings"] == DEFAULTS


@pytest.mark.parametrize(
    "bad",
    [
        {"push_to_talk": "maybe"},
        {"push_to_talk": None},
        {"talk_key": ""},
        {"talk_key": "x" * 33},
        {"talk_key": None},
        {"admin": True},
        [],
    ],
)
async def test_bad_settings_are_refused(client, sign_in, user, bad):
    sign_in(user)
    assert (await client.put(SETTINGS, json=bad)).status_code == 422
    assert (await User.get(id=user.id)).settings == UserSettings()


async def test_cookie_is_protected(client, google):
    flags = (await client.get(CALLBACK)).headers["set-cookie"].lower()
    assert all(flag in flags for flag in ("httponly", "secure", "samesite=lax"))


async def test_signing_out_ends_the_session(client, google):
    await client.get(CALLBACK)
    assert (await client.get(ME)).status_code == 200
    assert (await client.post("/api/auth/logout")).status_code == 204
    assert (await client.get(ME)).status_code == 401


async def test_signing_out_twice_is_fine(client):
    assert (await client.post("/api/auth/logout")).status_code == 204


async def test_only_our_own_cookies_are_trusted(client, user):
    real = cookie(settings.session_secret, user.id)
    assert (await client.get(ME, headers=real)).status_code == 200
    forged = cookie("wrong" * 8, user.id)
    assert (await client.get(ME, headers=forged)).status_code == 401


async def test_deleted_user_is_signed_out_and_their_attempts_go(
    client, google, scenario, scene
):
    await client.get(CALLBACK)
    user = await User.get()
    await Attempt.create(user=user, scenario=scenario, scene=scene)
    await user.delete()
    assert (await client.get(ME)).status_code == 401
    assert not await Attempt.exists()


@pytest.fixture
async def account(client, google):
    await client.get(CALLBACK)
    return await User.get(google_id="1")


@pytest.fixture
def write(scene):
    async def write(user, slug):
        return await Scenario.create(**scene.model_dump(), slug=slug, user=user, private=False)

    return write


@pytest.fixture
async def shared(account, write):
    return await write(account, "shared")


async def slugs(client):
    return {item["slug"] for item in (await client.get("/api/scenarios")).json()["items"]}


async def test_deleting_an_account_signs_it_out_everywhere(client, account):
    elsewhere = cookie(settings.session_secret, account.id)
    assert (await client.delete(ME)).status_code == 204
    assert (await client.get(ME)).status_code == (await client.delete(ME)).status_code == 401
    assert (await client.get(ME, headers=elsewhere)).status_code == 401


async def test_deleting_an_account_erases_nothing(client, account, shared, scenario, scene):
    await account.batch.add(scenario)
    await Attempt.create(user=account, scenario=shared, scene=scene)
    await client.delete(ME)
    await shared.refresh_from_db()
    assert (await User.get()).deleted and not shared.deleted
    assert await Attempt.all().count() == await scenario.added_by.all().count() == 1


async def test_signing_in_again_brings_everything_back(client, account, shared, write, scenario, scene):
    gone = await write(account, "gone")
    attempt = await Attempt.create(user=account, scenario=shared, scene=scene, started_at=datetime.now(UTC))
    await client.put(SETTINGS, json={"push_to_talk": True, "talk_key": "KeyV"})
    await client.delete(f"/api/scenarios/{gone.slug}")
    before = (await client.get(ME)).json()
    await client.delete(ME)
    await client.get(CALLBACK)
    assert (await client.get(ME)).json() == before
    assert await slugs(client) == {"s", "shared"}
    assert [item["id"] for item in (await client.get("/api/attempts")).json()["items"]] == [str(attempt.id)]


async def test_scenarios_of_a_deleted_account_are_hidden(client, account, other, shared, scenario, scene, sign_in):
    await other.batch.add(shared)
    attempt = await Attempt.create(user=other, scenario=shared, scene=scene)
    await client.delete(ME)
    sign_in(other)
    assert await slugs(client) == {"s"}
    assert (await client.get("/api/scenarios/shared")).status_code == 404
    assert (await client.post("/api/attempts?scenario=shared")).status_code == 404
    assert (await client.get(f"/api/attempts/{attempt.id}")).json()["scenario"]["title"] == scene.title
    await scenario.update_from_dict({"deleted": True}).save()
    assert (await client.post("/api/attempts")).status_code == 503
    account.deleted = False
    await account.save()
    assert await slugs(client) == {"shared"}
    assert (await client.post("/api/attempts")).status_code == 201


async def test_deleting_an_account_leaves_others_alone(client, account, other, write, sign_in):
    await write(other, "theirs")
    await client.delete(ME)
    await other.refresh_from_db()
    assert not other.deleted
    sign_in(other)
    assert await slugs(client) == {"theirs"}


async def test_deleting_an_account_does_not_give_minutes_back(client, account, scenario, scene, monkeypatch):
    now = datetime.now(UTC)
    minute = timedelta(minutes=1)
    await Attempt.create(user=account, scenario=scenario, scene=scene, started_at=now - minute, ended_at=now)
    await client.delete(ME)
    await client.get(CALLBACK)
    for limit in ("user_minutes", "site_minutes"):
        with monkeypatch.context() as patch, pytest.raises(HTTPException, check=lambda e: e.status_code == 429):
            patch.setattr(settings, limit, 1)
            await calls.check_caps(account)


def sent_home(reply):
    return (reply.status_code, reply.headers["location"]) == (307, "/")


@pytest.mark.parametrize("error", ["access_denied", "invalid_grant"])
async def test_unfinished_sign_in_creates_no_user(client, google, error):
    google.error = error
    assert sent_home(await client.get(CALLBACK))
    assert (await client.get(ME)).status_code == 401
    assert not await User.exists()


@pytest.mark.parametrize("params", [{}, {"state": "x", "code": "y"}])
async def test_forged_callback_is_refused(client, params):
    assert sent_home(await client.get(CALLBACK, params=params))
    assert (await client.get(ME)).status_code == 401
    assert not await User.exists()


@pytest.fixture
def real_google(monkeypatch):
    google = SimpleNamespace(key=KEY, claims={}, nonce=None, asked=None)

    def answer(request):
        if request.url.path == "/.well-known/openid-configuration":
            return {
                "issuer": GOOGLE,
                "authorization_endpoint": f"{GOOGLE}/authorize",
                "token_endpoint": f"{GOOGLE}/token",
                "jwks_uri": f"{GOOGLE}/keys",
                "id_token_signing_alg_values_supported": ["RS256"],
            }
        if request.url.path == "/keys":
            return {"keys": [KEY.as_dict(private=False)]}
        google.asked = request
        now = int(time.time())
        claims = {"iss": GOOGLE, "aud": "test-client", "sub": "7", "nonce": google.nonce}
        claims |= {"iat": now, "exp": now + 60} | google.claims
        token = jwt.encode({"alg": "RS256", "kid": "1"}, claims, google.key)
        return {"access_token": "x", "token_type": "Bearer", "id_token": token}

    transport = httpx2.MockTransport(lambda request: httpx2.Response(200, json=answer(request)))
    monkeypatch.setitem(oauth.google.client_kwargs, "transport", transport)
    monkeypatch.setattr(oauth.google, "server_metadata", {})
    return google


@pytest.fixture
def come_back(client, real_google):
    async def come_back():
        sent = await client.get("/api/auth/google")
        asked = dict(parse_qsl(urlsplit(sent.headers["location"]).query))
        real_google.nonce = asked["nonce"]
        return {"code": "y", "state": asked["state"]}

    return come_back


async def test_signing_in_with_google(client, come_back):
    reply = await client.get(CALLBACK, params=await come_back())
    assert (reply.status_code, reply.headers["location"]) == (307, "/")
    user = await User.get()
    assert user.google_id == "7"
    assert (await client.get(ME)).json() == {"id": str(user.id), "onboarded": False, "settings": DEFAULTS}


async def test_google_is_sent_our_secret_and_address(client, come_back, real_google):
    await client.get(CALLBACK, params=await come_back())
    login = b64encode(b"test-client:test-secret").decode()
    assert real_google.asked.headers["authorization"] == f"Basic {login}"
    sent = dict(parse_qsl(real_google.asked.content.decode()))
    assert (sent["code"], sent["redirect_uri"]) == ("y", settings.google_redirect_uri)


@pytest.mark.parametrize(
    "lie",
    [
        {"key": WRONG_KEY},
        {"claims": {"nonce": "x"}},
        {"claims": {"aud": "x"}},
        {"claims": {"iss": "x"}},
        {"claims": {"exp": 1}},
    ],
    ids=["wrong key", "replayed", "other app", "other issuer", "expired"],
)
async def test_untrusted_google_answer_signs_nobody_in(client, come_back, real_google, lie):
    vars(real_google).update(lie)
    assert sent_home(await client.get(CALLBACK, params=await come_back()))
    assert (await client.get(ME)).status_code == 401
    assert not await User.exists()


async def test_sign_in_link_works_only_once(client, come_back, real_google):
    link = await come_back()
    await client.get(CALLBACK, params=link)
    real_google.asked = None
    assert sent_home(await client.get(CALLBACK, params=link))
    assert real_google.asked is None
    assert (await client.get(ME)).status_code == 200


async def test_sign_in_link_works_only_in_its_own_browser(client, come_back):
    link = await come_back()
    client.cookies.clear()
    assert sent_home(await client.get(CALLBACK, params=link))
    assert (await client.get(ME)).status_code == 401
    assert not await User.exists()
