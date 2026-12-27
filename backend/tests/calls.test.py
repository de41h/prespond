import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from handlers import calls
from handlers.calls import LOST_CALL, MAX_CALL, MIN_CALL, claim_call
from models import Attempt
from settings import settings

MINUTE = timedelta(minutes=1)


@pytest.fixture
def claim(scenario, scene):
    async def claim(user):
        attempt = await Attempt.create(user=user, scenario=scenario, scene=scene)
        return await claim_call(attempt.id, user)

    return claim


@pytest.fixture
def past_call(scenario, scene):
    async def past_call(user, duration, ago=timedelta()):
        started_at = datetime.now(UTC) - ago
        ended_at = started_at + duration if duration else None
        await Attempt.create(
            user=user, scenario=scenario, scene=scene, started_at=started_at, ended_at=ended_at
        )

    return past_call


def refused(status):
    return pytest.raises(HTTPException, check=lambda e: e.status_code == status)


def test_a_running_call_is_never_called_lost():
    assert LOST_CALL >= MAX_CALL + timedelta(seconds=30)


async def test_attempt_gets_only_one_call(attempt, user):
    await claim_call(attempt.id, user)
    with refused(409):
        await claim_call(attempt.id, user)


async def test_two_calls_at_once_start_only_one(attempt, user):
    claims = [claim_call(attempt.id, user) for _ in range(2)]
    results = await asyncio.gather(*claims, return_exceptions=True)
    assert sorted(type(result).__name__ for result in results) == [
        "HTTPException",
        "timedelta",
    ]


@pytest.mark.parametrize("limit", ["user_minutes", "site_minutes"])
async def test_calls_at_once_cannot_share_the_same_minutes(
    user, claim, monkeypatch, limit
):
    monkeypatch.setattr(settings, limit, 1)
    claims = [claim(user) for _ in range(3)]
    results = await asyncio.gather(*claims, return_exceptions=True)
    assert results.count(MINUTE) == 1


async def test_postgres_locks_before_checking_the_minutes(user, claim, monkeypatch):
    steps = []

    async def execute_query(query):
        steps.append(query)

    async def check_caps(user):
        steps.append("check")
        return MINUTE

    @asynccontextmanager
    async def in_transaction():
        capabilities = SimpleNamespace(dialect="postgres")
        yield SimpleNamespace(capabilities=capabilities, execute_query=execute_query)

    monkeypatch.setattr(calls, "in_transaction", in_transaction)
    monkeypatch.setattr(calls, "check_caps", check_caps)
    assert await claim(user) == MINUTE
    assert steps == ["SELECT pg_advisory_xact_lock(112)", "check"]


async def test_call_is_only_for_the_attempts_user(attempt, other):
    with refused(409):
        await claim_call(attempt.id, other)
    await attempt.refresh_from_db()
    assert attempt.started_at is None


async def test_refused_call_leaves_the_attempt_unused(attempt, user, monkeypatch):
    monkeypatch.setattr(settings, "user_minutes", 0)
    with refused(429):
        await claim_call(attempt.id, user)
    await attempt.refresh_from_db()
    assert attempt.started_at is None


async def test_a_call_in_progress_holds_its_full_time(user, claim, monkeypatch):
    monkeypatch.setattr(settings, "user_minutes", 6)
    assert await claim(user) == MAX_CALL
    assert await claim(user) == 6 * MINUTE - MAX_CALL
    with refused(429):
        await claim(user)


@pytest.mark.parametrize("limit", ["user_minutes", "site_minutes"])
async def test_minutes_come_back_after_a_day(
    user, claim, past_call, monkeypatch, limit
):
    monkeypatch.setattr(settings, limit, 1)
    await past_call(user, MINUTE, ago=timedelta(hours=24, seconds=5))
    assert await claim(user) == MINUTE
    with refused(429):
        await claim(user)


@pytest.mark.parametrize("limit", ["user_minutes", "site_minutes"])
async def test_minutes_from_today_still_count(
    user, claim, past_call, monkeypatch, limit
):
    monkeypatch.setattr(settings, limit, 1)
    await past_call(user, MINUTE, ago=timedelta(hours=23, minutes=59))
    with refused(429):
        await claim(user)


async def test_user_minutes_are_not_shared(user, other, claim, monkeypatch):
    monkeypatch.setattr(settings, "user_minutes", 1)
    await claim(user)
    assert await claim(other) == MINUTE


async def test_site_minutes_are_shared_by_everyone(user, other, claim, monkeypatch):
    monkeypatch.setattr(settings, "site_minutes", 1)
    assert await claim(user) == MINUTE
    with refused(429):
        await claim(other)


@pytest.mark.parametrize("limit", ["user_minutes", "site_minutes"])
async def test_shortest_useful_call(user, claim, past_call, monkeypatch, limit):
    monkeypatch.setattr(settings, limit, 1)
    await past_call(user, MINUTE - MIN_CALL)
    assert await claim(user) == MIN_CALL


@pytest.mark.parametrize("limit", ["user_minutes", "site_minutes"])
async def test_too_little_time_left(user, claim, past_call, monkeypatch, limit):
    monkeypatch.setattr(settings, limit, 1)
    await past_call(user, MINUTE - MIN_CALL + timedelta(seconds=1))
    with refused(429):
        await claim(user)


@pytest.mark.parametrize("limit", ["user_minutes", "site_minutes"])
async def test_unfinished_call_counts_as_the_longest(
    user, claim, past_call, monkeypatch, limit
):
    monkeypatch.setattr(settings, limit, 6)
    await past_call(user, None, ago=timedelta(hours=1))
    assert await claim(user) == 6 * MINUTE - MAX_CALL


async def test_only_the_time_really_used_counts(user, claim, past_call, monkeypatch):
    monkeypatch.setattr(settings, "user_minutes", 3)
    for _ in range(4):
        await past_call(user, timedelta(seconds=30))
    assert await claim(user) == MINUTE
