from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi_pagination import add_pagination
from starlette.middleware.sessions import SessionMiddleware
from tortoise.contrib.fastapi import RegisterTortoise

from handlers.scenarios import load_data
from settings import TORTOISE_ORM, settings
from views import attempts, auth, health, scenarios


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with RegisterTortoise(app, config=TORTOISE_ORM):
        await load_data()
        yield


app = FastAPI(title="Prespond", lifespan=lifespan)
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.session_secret,
    https_only=True
)

auth_router = APIRouter(prefix="/auth", tags=["auth"])
auth_router.add_api_route("/google", auth.google_login, methods=["GET"])
auth_router.add_api_route("/google/callback", auth.google_callback, methods=["GET"])
auth_router.add_api_route("/me", auth.me, methods=["GET"])
auth_router.add_api_route("/me", auth.delete_account, methods=["DELETE"], status_code=204)
auth_router.add_api_route("/onboarded", auth.finish_onboarding, methods=["POST"], status_code=204)
auth_router.add_api_route("/settings", auth.save_settings, methods=["PUT"], status_code=204)
auth_router.add_api_route("/logout", auth.logout, methods=["POST"], status_code=204)

scenario_router = APIRouter(prefix="/scenarios", tags=["scenarios"])
scenario_router.add_api_route("", scenarios.list_scenarios, methods=["GET"])
scenario_router.add_api_route("", scenarios.create_scenario, methods=["POST"], status_code=201)
scenario_router.add_api_route("/{slug}", scenarios.get_scenario, methods=["GET"])
scenario_router.add_api_route("/{slug}", scenarios.edit_scenario, methods=["PUT"], status_code=204)
scenario_router.add_api_route("/{slug}", scenarios.delete_scenario, methods=["DELETE"], status_code=204)
scenario_router.add_api_route("/{slug}/batch", scenarios.add_to_batch, methods=["PUT"], status_code=204)
scenario_router.add_api_route("/{slug}/batch", scenarios.remove_from_batch, methods=["DELETE"], status_code=204)

attempt_router = APIRouter(prefix="/attempts", tags=["attempts"])
attempt_router.add_api_route("", attempts.list_attempts, methods=["GET"])
attempt_router.add_api_route("", attempts.create_attempt, methods=["POST"], status_code=201)
attempt_router.add_api_route("/{attempt_id}", attempts.get_attempt, methods=["GET"])
attempt_router.add_api_route("/{attempt_id}/grade", attempts.grade_attempt, methods=["POST"])
attempt_router.add_api_websocket_route("/{attempt_id}/call", attempts.take_call)

router = APIRouter(prefix="/api")
router.add_api_route("/health", health.health, methods=["GET"])
router.include_router(auth_router)
router.include_router(scenario_router)
router.include_router(attempt_router)

app.include_router(router)
add_pagination(app)
