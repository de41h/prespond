from typing import Literal
from uuid import uuid7

from pydantic import BaseModel
from tortoise import fields
from tortoise.models import Model


class Scenario(BaseModel):
    slug: str
    item: str
    seller: str
    asking_price: int
    lowest_price: int
    price_step: int
    tactics: dict[str, str]


class Message(BaseModel):
    role: Literal["assistant", "user"]
    content: str


class Transcript(BaseModel):
    messages: list[Message]


class Grade(BaseModel):
    outcome: Literal["deal", "no_deal", "unclear"]
    final_price: int | None
    tactics: dict[str, bool]
    score: int | None


class FeedbackPoint(BaseModel):
    text: str
    quote: str | None


class Feedback(BaseModel):
    went_well: list[FeedbackPoint]
    missed: list[FeedbackPoint]
    try_next: list[str]


class Attempt(Model):
    id = fields.UUIDField(primary_key=True, default=uuid7)
    scenario = fields.JSONField(field_type=Scenario)
    interaction_id = fields.CharField(max_length=255, unique=True, null=True)
    transcript = fields.JSONField(field_type=Transcript, null=True)
    grade = fields.JSONField(field_type=Grade, null=True)
    feedback = fields.JSONField(field_type=Feedback, null=True)
    graded_at = fields.DatetimeField(null=True)
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta(Model.Meta):
        table = "attempts"
