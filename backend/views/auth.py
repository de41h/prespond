from authlib.integrations.starlette_client import OAuthError
from fastapi import HTTPException, Request
from fastapi.responses import RedirectResponse

from handlers.auth import CurrentUser, oauth
from models import User, UserSettings
from settings import settings


async def google_login(request: Request):
    return await oauth.google.authorize_redirect(request, settings.google_redirect_uri)


async def google_callback(request: Request):
    try:
        token = await oauth.google.authorize_access_token(request)
    except OAuthError as error:
        if error.error == "access_denied": return RedirectResponse("/")
        raise HTTPException(400, "Google sign-in failed, please try again")
    user, _ = await User.get_or_create(google_id=token["userinfo"]["sub"])
    if user.deleted:
        user.deleted = False
        await user.save(update_fields=["deleted"])
    request.session.clear()
    request.session["user_id"] = str(user.id)
    return RedirectResponse("/")


async def me(user: CurrentUser):
    return {"id": user.id, "onboarded": user.onboarded, "settings": user.settings}


async def finish_onboarding(user: CurrentUser):
    user.onboarded = True
    await user.save(update_fields=["onboarded"])


async def save_settings(user: CurrentUser, body: UserSettings):
    user.settings = body
    await user.save(update_fields=["settings"])


async def delete_account(request: Request, user: CurrentUser):
    user.deleted = True
    await user.save(update_fields=["deleted"])
    request.session.clear()


async def logout(request: Request):
    request.session.clear()
