from enum import StrEnum
from uuid import UUID

from tortoise import fields

from models.base import UUIDTimestampedModel
from models.user import User


class Difficulty(StrEnum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class Scenario(UUIDTimestampedModel):
    user = fields.ForeignKey(User, related_name="scenarios", null=True, on_delete=fields.SET_NULL)
    user_id: UUID | None
    slug = fields.CharField(max_length=255, unique=True)
    title = fields.CharField(max_length=100)
    difficulty = fields.CharEnumField(Difficulty, max_length=10)
    prompt = fields.TextField()
    private = fields.BooleanField(default=True, db_default=True)
    deleted = fields.BooleanField(default=False, db_default=False)
    added_by = fields.ManyToManyField(User, related_name="batch", through="batches")

    class Meta(UUIDTimestampedModel.Meta):
        abstract = False
        table = "scenarios"
