from typing import Literal
from uuid import uuid7

from pydantic import BaseModel
from tortoise import fields
from tortoise.models import Model


class Scenario(BaseModel):
    slug: str
    emergency: str
    caller: str
    location: str
    facts: list[str]
    checklist: dict[str, str]


class Message(BaseModel):
    role: Literal["agent", "user", "system"]
    content: str


class Transcript(BaseModel):
    messages: list[Message]


class Grade(BaseModel):
    checklist: dict[str, Literal[1, 2, 3, 4, 5]]
    score: int


class FeedbackPoint(BaseModel):
    text: str
    quote: str | None


class Feedback(BaseModel):
    good: list[FeedbackPoint]
    bad: list[FeedbackPoint]
    tips: list[str]


class User(Model):
    id = fields.UUIDField(primary_key=True, default=uuid7)
    google_id = fields.CharField(max_length=255, unique=True)
    email = fields.CharField(max_length=320)
    name = fields.CharField(max_length=255)
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta(Model.Meta):
        table = "users"


class Attempt(Model):
    id = fields.UUIDField(primary_key=True, default=uuid7)
    user = fields.ForeignKey("models.User", related_name="attempts")
    scenario = fields.JSONField(field_type=Scenario)
    interaction_id = fields.CharField(max_length=255, unique=True, null=True)
    transcript = fields.JSONField(field_type=Transcript, null=True)
    grade = fields.JSONField(field_type=Grade, null=True)
    feedback = fields.JSONField(field_type=Feedback, null=True)
    started_at = fields.DatetimeField(null=True)
    graded_at = fields.DatetimeField(null=True)
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta(Model.Meta):
        table = "attempts"
