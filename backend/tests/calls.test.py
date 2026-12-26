from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from fastapi import HTTPException

from calls import claim_call
from models import Attempt, Scenario, User
from settings import settings

SCENARIO = Scenario(
    slug="s",
    emergency="e",
    caller="c",
    location="l",
    facts=[],
    checklist={},
)


async def new_user(google_id: str) -> User:
    return await User.create(google_id=google_id, email="a@example.com", name="A")


async def new_attempt(user: User, started_at: datetime | None = None) -> UUID:
    attempt = await Attempt.create(user=user, scenario=SCENARIO, started_at=started_at)
    return attempt.id


async def refused(attempt_id: UUID, user: User) -> int:
    with pytest.raises(HTTPException) as error:
        await claim_call(attempt_id, user)
    return error.value.status_code


def test_attempt_gets_one_call_and_only_for_its_user(run):
    async def test():
        user, other = await new_user("1"), await new_user("2")
        attempt = await new_attempt(user)
        assert await refused(attempt, other) == 409
        await claim_call(attempt, user)
        assert await refused(attempt, user) == 409

    run(test)


def test_user_cap_ignores_old_calls_and_other_users(run, monkeypatch):
    monkeypatch.setattr(settings, "user_limit", 1)

    async def test():
        user, now = await new_user("1"), datetime.now(UTC)
        await new_attempt(user, started_at=now - timedelta(hours=25))
        await claim_call(await new_attempt(user), user)
        assert await refused(await new_attempt(user), user) == 429
        other = await new_user("2")
        await claim_call(await new_attempt(other), other)

    run(test)


def test_site_cap_covers_everyone(run, monkeypatch):
    monkeypatch.setattr(settings, "site_limit", 1)

    async def test():
        first, second = await new_user("1"), await new_user("2")
        await claim_call(await new_attempt(first), first)
        assert await refused(await new_attempt(second), second) == 429

    run(test)
