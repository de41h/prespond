import asyncio
import os

os.environ["DATABASE_URL"] = "sqlite://:memory:"
os.environ["SESSION_SECRET"] = "test" * 8
os.environ["GOOGLE_CLIENT_ID"] = "test-client"
os.environ["GOOGLE_CLIENT_SECRET"] = "test-secret"

import pytest
from tortoise import Tortoise


@pytest.fixture
def run():
    def run_with_db(test):
        async def with_db():
            await Tortoise.init(
                db_url="sqlite://:memory:", modules={"models": ["models"]}
            )
            try:
                await Tortoise.generate_schemas()
                await test()
            finally:
                await Tortoise.close_connections()

        asyncio.run(with_db())

    return run_with_db
