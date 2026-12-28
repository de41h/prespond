from typing import Annotated

from authlib.integrations.starlette_client import OAuth
from fastapi import Depends, HTTPException
from fastapi.requests import HTTPConnection

from models import User
from settings import settings

oauth = OAuth()
oauth.register(
    "google",
    client_id=settings.google_client_id,
    client_secret=settings.google_client_secret,
    server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
    client_kwargs={"scope": "openid"},
)


async def get_current_user(request: HTTPConnection) -> User:
    user_id = request.session.get("user_id")
    user = await User.get_or_none(id=user_id, deleted=False) if user_id else None
    if not user: raise HTTPException(401, "Please sign in")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
