from typing import Annotated

from authlib.integrations.starlette_client import OAuth, OAuthError
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse

from models import User
from settings import settings

router = APIRouter(prefix="/api/auth")

oauth = OAuth()
oauth.register(
    "google",
    client_id=settings.google_client_id,
    client_secret=settings.google_client_secret,
    server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
    client_kwargs={"scope": "openid email profile"},
)


async def get_current_user(request: Request) -> User:
    user_id = request.session.get("user_id")
    user = await User.get_or_none(id=user_id) if user_id else None
    if not user:
        raise HTTPException(401, "Please sign in")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


@router.get("/google")
async def google_login(request: Request):
    return await oauth.google.authorize_redirect(request, settings.google_redirect_uri)


@router.get("/google/callback")
async def google_callback(request: Request):
    try:
        token = await oauth.google.authorize_access_token(request)
    except OAuthError as error:
        if error.error == "access_denied":
            return RedirectResponse("/")
        raise HTTPException(400, "Google sign-in failed, please try again")
    info = token["userinfo"]
    user, _ = await User.update_or_create(
        google_id=info["sub"],
        defaults={"email": info["email"], "name": info.get("name", "")},
    )
    request.session.clear()
    request.session["user_id"] = str(user.id)
    return RedirectResponse("/")


@router.get("/me")
async def me(user: CurrentUser):
    return {"name": user.name, "email": user.email}


@router.post("/logout", status_code=204)
async def logout(request: Request):
    request.session.clear()
