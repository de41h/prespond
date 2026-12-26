import json
from base64 import b64decode, b64encode
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
from authlib.integrations.starlette_client import OAuthError
from itsdangerous import TimestampSigner

from handlers.auth import oauth
from models import Attempt, User
from settings import settings

CALLBACK = "/api/auth/google/callback"
ME = "/api/auth/me"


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
    assert (await client.get(ME)).json() == {"id": str(user.id)}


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
    client, google, scenario
):
    await client.get(CALLBACK)
    user = await User.get()
    await Attempt.create(user=user, scenario=scenario)
    await user.delete()
    assert (await client.get(ME)).status_code == 401
    assert not await Attempt.exists()


@pytest.mark.parametrize(
    ("error", "status"), [("access_denied", 307), ("invalid_grant", 400)]
)
async def test_unfinished_sign_in_creates_no_user(client, google, error, status):
    google.error = error
    assert (await client.get(CALLBACK)).status_code == status
    assert (await client.get(ME)).status_code == 401
    assert not await User.exists()


@pytest.mark.parametrize("params", [{}, {"state": "x", "code": "y"}])
async def test_forged_callback_is_refused(client, params):
    assert (await client.get(CALLBACK, params=params)).status_code == 400
    assert not await User.exists()
