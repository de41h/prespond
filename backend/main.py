from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from starlette.middleware.sessions import SessionMiddleware
from tortoise.contrib.fastapi import RegisterTortoise

from settings import TORTOISE_ORM, settings
from views import attempts, auth, health


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with RegisterTortoise(app, config=TORTOISE_ORM):
        yield


app = FastAPI(title="Prespond", lifespan=lifespan)
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.session_secret,
    https_only=True
)

router = APIRouter(prefix="/api")
router.add_api_route("/health", health.health, methods=["GET"])
router.add_api_route("/auth/google", auth.google_login, methods=["GET"])
router.add_api_route("/auth/google/callback", auth.google_callback, methods=["GET"])
router.add_api_route("/auth/me", auth.me, methods=["GET"])
router.add_api_route("/auth/logout", auth.logout, methods=["POST"], status_code=204)
router.add_api_route("/attempts", attempts.list_attempts, methods=["GET"])
router.add_api_route("/attempts", attempts.create_attempt, methods=["POST"], status_code=201)
router.add_api_route("/attempts/{attempt_id}", attempts.get_attempt, methods=["GET"])

app.include_router(router)
