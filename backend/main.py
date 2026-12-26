from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware
from tortoise.contrib.fastapi import RegisterTortoise

import auth
from models import Attempt
from settings import TORTOISE_ORM, settings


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
app.include_router(auth.router)


@app.get("/api/health")
async def health():
    await Attempt.exists()
    return {"status": "ok"}
