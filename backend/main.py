from contextlib import asynccontextmanager

from fastapi import FastAPI
from tortoise.contrib.fastapi import RegisterTortoise

from models import Attempt
from settings import TORTOISE_ORM


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with RegisterTortoise(app, config=TORTOISE_ORM):
        yield


app = FastAPI(title="Cheapskate", lifespan=lifespan)


@app.get("/api/health")
async def health():
    await Attempt.exists()
    return {"status": "ok"}
