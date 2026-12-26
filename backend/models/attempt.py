from typing import Literal

from tortoise import fields

from models.base import StrictBaseModel, UUIDTimestampedModel
from models.scenario import Scenario
from models.user import User


class Message(StrictBaseModel):
    role: Literal["agent", "user", "system"]
    content: str


class Transcript(StrictBaseModel):
    messages: list[Message]


class Grade(StrictBaseModel):
    checklist: dict[str, Literal[1, 2, 3, 4, 5]]
    score: int


class FeedbackPoint(StrictBaseModel):
    text: str
    quote: str | None


class Feedback(StrictBaseModel):
    good: list[FeedbackPoint]
    bad: list[FeedbackPoint]
    tips: list[str]


class Attempt(UUIDTimestampedModel):
    user = fields.ForeignKey(User, related_name="attempts")
    scenario = fields.ForeignKey(Scenario, related_name="attempts", on_delete=fields.RESTRICT)
    transcript = fields.JSONField(field_type=Transcript, null=True)
    grade = fields.JSONField(field_type=Grade, null=True)
    feedback = fields.JSONField(field_type=Feedback, null=True)
    duration = fields.DurationField(null=True)
    started_at = fields.DatetimeField(null=True)
    ended_at = fields.DateTimeField(null=True)
    grading_at = fields.DatetimeField(null=True)
    graded_at = fields.DatetimeField(null=True)

    class Meta(UUIDTimestampedModel.Meta):
        abstract = False
        table = "attempts"
