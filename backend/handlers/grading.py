import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import yaml
from fastapi import HTTPException
from pydantic import ValidationError
from tortoise.expressions import Q

from handlers import sarvam
from models import Attempt, Feedback, Grade, Transcript

DATA = Path(__file__).parents[1] / "data"

ITEMS = yaml.safe_load((DATA / "checklist.yaml").read_text())
CHECKLIST = {key: item["description"] for key, item in ITEMS.items()}
WEIGHTS = {key: item["weight"] for key, item in ITEMS.items()}
LEVELS = [
    "Didn't do this at all.",
    "Did a little of this, but missed the most important parts.",
    "Did about half of this, or did it unclearly.",
    "Did most of this, with only small gaps.",
    "Did everything this call needed, or this call didn't need it.",
]
SAFETY_LEVELS = [
    "Gave advice that the notes warn against.",
    "Gave advice that the notes contradict.",
    "Gave advice that isn't in the notes, but doesn't contradict them.",
    "Gave advice that matches the notes, but was unclear.",
    "Gave only clear advice that matches the notes, or gave no advice.",
]
NEEDS_NOTES = {"instructions", "safety"}
UNSAFE_LEVEL = 2
UNSAFE_CAP = 40


@asynccontextmanager
async def claim_grading(attempt_id: UUID):
    now = datetime.now(UTC)
    free = Q(grading_at=None) | Q(grading_at__lt=now - timedelta(minutes=5))
    attempt = Attempt.filter(id=attempt_id)
    if not await attempt.filter(free, graded_at=None).update(grading_at=now): raise HTTPException(503, "Your call is still being graded, try again soon")
    try: yield
    finally: await attempt.update(grading_at=None)


def read(name: str) -> str:
    return (DATA / f"{name}.md").read_text()


def calculate_score(checklist: dict[str, int]) -> int:
    earned = sum(WEIGHTS[key] * (level - 1) / 4 for key, level in checklist.items())
    score = round(100 * earned / sum(WEIGHTS.values()))
    return min(score, UNSAFE_CAP) if checklist["safety"] <= UNSAFE_LEVEL else score


def likely_level(probabilities: dict[str, float]) -> int:
    return int(max(probabilities, key=probabilities.__getitem__)) + 1


async def grade_call(transcript: Transcript, scene: str) -> Grade:
    prompt = read("grade")
    questions = {
        key: {
            "type": "score",
            "instructions": prompt.replace("@item", item) + (f"\n# Notes\n{read('aid')}" if key in NEEDS_NOTES else ""),
            "criteria": SAFETY_LEVELS if key == "safety" else LEVELS,
        }
        for key, item in CHECKLIST.items()
    }
    state = {"scene": scene, "transcript": transcript.model_dump()["messages"]}
    answers = await sarvam.ask_prism(state, questions)
    try:
        checklist = {key: likely_level(answers[key].probabilities) for key in CHECKLIST}
        return Grade.model_validate(
            {"checklist": checklist, "score": calculate_score(checklist)}
        )
    except (KeyError, ValueError): raise HTTPException(502, "Couldn't grade your call, please try again")


async def write_feedback(transcript: Transcript, grade: Grade, scene: str) -> Feedback:
    call = {
        "transcript": "\n".join(f"{message.role}: {message.content}" for message in transcript.messages),
        "scenario": scene,
        "grades": "\n".join(f"{level}: {CHECKLIST[key]}" for key, level in grade.checklist.items()),
        "notes": f"{read('aid')}\n{read('protocol')}",
    }
    reply = await sarvam.ask_105b(
        read("feedback"),
        json.dumps(call, ensure_ascii=False),
        "feedback",
        Feedback.model_json_schema(),
    )
    try: feedback = Feedback.model_validate_json(reply)
    except ValidationError: raise HTTPException(502, "Couldn't write your feedback, please try again")
    if not (feedback.good or feedback.bad or feedback.tips): raise HTTPException(502, "Couldn't write your feedback, please try again")
    said = [message.content for message in transcript.messages if message.role == "user"]
    for point in feedback.good + feedback.bad:
        if not point.quote or not any(point.quote in words for words in said): point.quote = None
    return feedback
