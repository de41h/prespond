from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException
from tortoise.queryset import QuerySet
from tortoise.transactions import in_transaction

from models import Attempt, User
from settings import settings

MAX_CALL = timedelta(seconds=270)
MIN_CALL = timedelta(seconds=30)
LOST_CALL = timedelta(minutes=5)


async def check_caps(user: User) -> timedelta:
    day_ago = datetime.now(UTC) - timedelta(hours=24)
    recent = Attempt.filter(started_at__gte=day_ago)

    async def time_left(calls: QuerySet[Attempt], minutes: int) -> timedelta:
        times = await calls.values_list("started_at", "ended_at")
        used = (ended - started if ended else MAX_CALL for started, ended in times)
        return timedelta(minutes=minutes) - sum(used, timedelta())

    user_left = await time_left(recent.filter(user=user), settings.user_minutes)
    if user_left < MIN_CALL: raise HTTPException(429, "You've used all your practice minutes for today")
    site_left = await time_left(recent, settings.site_minutes)
    if site_left < MIN_CALL: raise HTTPException(429, "Prespond is out of minutes for today")
    return min(user_left, site_left, MAX_CALL)


async def claim_call(attempt_id: UUID, user: User) -> timedelta:
    async with in_transaction() as db:
        if db.capabilities.dialect == "postgres": await db.execute_query("SELECT pg_advisory_xact_lock(112)")
        limit = await check_caps(user)
        unused = Attempt.filter(id=attempt_id, user=user, started_at=None)
        if not await unused.update(started_at=datetime.now(UTC)): raise HTTPException(409, "This attempt can't start a call")
    return limit
