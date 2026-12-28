from enum import StrEnum
from typing import Literal
from uuid import UUID

from tortoise import fields

from models.base import StrictBaseModel, UUIDTimestampedModel
from models.scenario import Difficulty, Scenario
from models.user import User


class Language(StrEnum):
    BENGALI = "bn-IN"
    ENGLISH = "en-IN"
    GUJARATI = "gu-IN"
    HINDI = "hi-IN"
    KANNADA = "kn-IN"
    MALAYALAM = "ml-IN"
    MARATHI = "mr-IN"
    ODIA = "or-IN"
    PUNJABI = "pa-IN"
    TAMIL = "ta-IN"
    TELUGU = "te-IN"


class Scene(StrictBaseModel):
    title: str
    difficulty: Difficulty
    prompt: str


class Message(StrictBaseModel):
    role: Literal["agent", "user", "system"]
    content: str


class Transcript(StrictBaseModel):
    messages: list[Message]


class Grade(StrictBaseModel):
    checklist: dict[str, Literal[1, 2, 3, 4, 5]]
    score: int


class FeedbackPoint(StrictBaseModel):
    quote: str | None
    text: str


class Feedback(StrictBaseModel):
    good: list[FeedbackPoint]
    bad: list[FeedbackPoint]
    tips: list[str]


class Attempt(UUIDTimestampedModel):
    user = fields.ForeignKey(User, related_name="attempts")
    user_id: UUID
    scenario = fields.ForeignKey(Scenario, related_name="attempts", on_delete=fields.RESTRICT)
    scene = fields.JSONField[Scene](field_type=Scene)
    language = fields.CharEnumField(Language, max_length=5, default=Language.ENGLISH, db_default=Language.ENGLISH)
    transcript = fields.JSONField[Transcript | None](field_type=Transcript, null=True)
    grade = fields.JSONField[Grade | None](field_type=Grade, null=True)
    feedback = fields.JSONField[Feedback | None](field_type=Feedback, null=True)
    started_at = fields.DatetimeField(null=True)
    ended_at = fields.DateTimeField(null=True)
    grading_at = fields.DatetimeField(null=True)
    graded_at = fields.DatetimeField(null=True)

    class Meta(UUIDTimestampedModel.Meta):
        abstract = False
        table = "attempts"
        indexes = (("user_id", "created_at"), ("scenario_id",), ("started_at",))
