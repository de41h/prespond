import asyncio
from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException, WebSocket
from fastapi_pagination import Page
from fastapi_pagination.ext.tortoise import apaginate

from handlers.auth import CurrentUser
from handlers.calls import LOST_CALL, check_caps, claim_call
from handlers.grading import claim_grading, grade_call, write_feedback
from handlers.scenarios import pick_scenario
from models import Attempt, Language, Scene, Transcript, User
from pipe.languages import LANGUAGES

LAST_WORDS = 3


async def find_attempt(attempt_id: UUID, user: User) -> Attempt:
    attempt = await Attempt.get_or_none(id=attempt_id, user=user).select_related("scenario")
    if not attempt: raise HTTPException(404, "Attempt not found")
    return attempt


def show_attempt(attempt: Attempt) -> dict:
    return {
        "scenario": {
            "slug": attempt.scenario.slug,
            "title": attempt.scene.title,
            "prompt": attempt.scene.prompt if attempt.graded_at else None,
        },
        "transcript": attempt.transcript,
        "grade": attempt.grade,
        "feedback": attempt.feedback,
    }


async def create_attempt(user: CurrentUser, scenario: str | None = None):
    await check_caps(user)
    picked = await pick_scenario(scenario, user)
    attempt = await Attempt.create(user=user, scenario=picked, scene=Scene.model_validate(picked, from_attributes=True))
    return {"id": attempt.id}


async def list_attempts(user: CurrentUser) -> Page[dict]:
    return await apaginate(
        Attempt.filter(user=user, started_at__isnull=False)
        .order_by("-created_at", "-id")
        .only("id", "scene", "grade", "created_at"),
        transformer=lambda attempts: [
            {
                "id": attempt.id,
                "title": attempt.scene.title,
                "created_at": attempt.created_at,
                "score": attempt.grade.score if attempt.grade else None,
            }
            for attempt in attempts
        ],
    )


async def get_attempt(attempt_id: UUID, user: CurrentUser):
    return show_attempt(await find_attempt(attempt_id, user))


async def take_call(
    websocket: WebSocket,
    attempt_id: UUID,
    user: CurrentUser,
    language: Language = Language.ENGLISH,
):
    from pipe.caller import make_transport, run_call

    limit = await claim_call(attempt_id, user)
    attempt = await find_attempt(attempt_id, user)
    attempt.language = language

    async def save(transcript: Transcript):
        attempt.transcript = transcript if transcript.messages else None
        await attempt.save(update_fields=["transcript", "language"])

    try:
        await websocket.accept()
        await save(await run_call(make_transport(websocket), attempt.scene.prompt, attempt.scene.difficulty, language, limit.total_seconds(), save))
    finally:
        if attempt.transcript: attempt.ended_at = datetime.now(UTC)
        else: attempt.started_at = None
        await attempt.save(update_fields=["transcript", "started_at", "ended_at"])


async def grade_attempt(attempt_id: UUID, user: CurrentUser):
    attempt = await find_attempt(attempt_id, user)
    if not attempt.started_at: raise HTTPException(409, "This attempt hasn't had a call yet")
    if not attempt.transcript and datetime.now(UTC) - attempt.started_at > LOST_CALL: raise HTTPException(410, "This call was lost, please start a new one")
    if not attempt.transcript: raise HTTPException(503, "The transcript isn't ready yet, try again soon")
    if attempt.graded_at: return show_attempt(attempt)
    if not attempt.ended_at: await asyncio.sleep(LAST_WORDS)
    async with claim_grading(attempt_id):
        attempt = await find_attempt(attempt_id, user)
        assert attempt.transcript
        if not attempt.grade:
            attempt.grade = await grade_call(attempt.transcript, attempt.scene.prompt)
            await attempt.save(update_fields=["grade"])
        attempt.feedback = await write_feedback(attempt.transcript, attempt.grade, attempt.scene.prompt, LANGUAGES[attempt.language][0])
        attempt.graded_at = datetime.now(UTC)
        await attempt.save(update_fields=["feedback", "graded_at"])
    return show_attempt(attempt)
