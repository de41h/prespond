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
GOOD_LEVEL = 4
MAX_POINTS = 3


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


def safety_level(probabilities: dict[str, float]) -> int:
    unsafe = {level: chance for level, chance in probabilities.items() if int(level) < UNSAFE_LEVEL}
    rest = [chance for level, chance in probabilities.items() if level not in unsafe]
    return likely_level(unsafe if sum(unsafe.values()) > max(rest, default=0) else probabilities)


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
        checklist = {key: (safety_level if key == "safety" else likely_level)(answers[key].probabilities) for key in CHECKLIST}
        return Grade.model_validate(
            {"checklist": checklist, "score": calculate_score(checklist)}
        )
    except (KeyError, ValueError): raise HTTPException(502, "Couldn't grade your call, please try again")


def feedback_schema(expected: dict[str, bool]) -> dict:
    schema = Feedback.model_json_schema()
    for name, needed in expected.items(): schema["properties"][name] |= {"minItems": int(needed), "maxItems": MAX_POINTS * needed}
    return schema


async def write_feedback(transcript: Transcript, grade: Grade, scene: str, language: str) -> Feedback:
    levels = grade.checklist
    did_well = [CHECKLIST[key] for key, level in levels.items() if level >= GOOD_LEVEL and key != "safety"]
    missed = [CHECKLIST[key] for key in sorted(levels, key=lambda key: (key != "safety", -WEIGHTS[key])) if levels[key] < (UNSAFE_LEVEL + 1 if key == "safety" else GOOD_LEVEL)]
    expected = {"good": bool(did_well), "bad": bool(missed), "tips": True}
    call = {
        "transcript": "\n".join(f"{message.role}: {message.content}" for message in transcript.messages),
        "scenario": scene,
        "did_well": did_well,
        "missed": missed,
        "notes": f"{read('aid')}\n{read('protocol')}",
    }
    reply = await sarvam.ask_105b(
        read("feedback").replace("@language", language),
        json.dumps(call, ensure_ascii=False),
        "feedback",
        feedback_schema(expected),
    )
    try: feedback = Feedback.model_validate_json(reply)
    except ValidationError: raise HTTPException(502, "Couldn't write your feedback, please try again")
    for name, needed in expected.items():
        points = getattr(feedback, name)[:MAX_POINTS * needed]
        if needed and not points: raise HTTPException(502, "Couldn't write your feedback, please try again")
        setattr(feedback, name, points)
    said = [message.content for message in transcript.messages if message.role == "user"]
    for point in feedback.good + feedback.bad:
        point.quote = (point.quote or "").removeprefix("user:").strip()
        if not point.quote or not any(point.quote in words for words in said): point.quote = None
    return feedback
