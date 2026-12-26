from authlib.integrations.starlette_client import OAuthError
from httpx2 import ASGITransport, AsyncClient

from auth import oauth
from main import app
from models import User

CALLBACK = "/api/auth/google/callback"


def browser() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app), base_url="https://test")


def google_returns(monkeypatch, info=None, error=None):
    async def authorize_access_token(request):
        if error:
            raise OAuthError(error=error)
        return {"userinfo": info}

    monkeypatch.setattr(oauth.google, "authorize_access_token", authorize_access_token)


def test_sign_in_creates_one_user_then_updates_it(run, monkeypatch):
    async def test():
        async with browser() as client:
            assert (await client.get("/api/auth/me")).status_code == 401
            for name in ("Old", "New"):
                info = {"sub": "1", "email": "a@example.com", "name": name}
                google_returns(monkeypatch, info)
                assert (await client.get(CALLBACK)).headers["location"] == "/"
            me = await client.get("/api/auth/me")
            assert me.json() == {"name": "New", "email": "a@example.com"}
            assert await User.all().count() == 1
            await client.post("/api/auth/logout")
            assert (await client.get("/api/auth/me")).status_code == 401

    run(test)


def test_cancelled_failed_and_forged_sign_ins_create_no_user(run, monkeypatch):
    async def test():
        async with browser() as client:
            forged = await client.get(CALLBACK, params={"state": "x", "code": "y"})
            assert forged.status_code == 400
            google_returns(monkeypatch, error="access_denied")
            assert (await client.get(CALLBACK)).headers["location"] == "/"
            google_returns(monkeypatch, error="invalid_grant")
            assert (await client.get(CALLBACK)).status_code == 400
            assert await User.all().count() == 0

    run(test)
