from typing import TYPE_CHECKING

from pydantic import Field
from tortoise import fields

from models.base import StrictBaseModel, UUIDTimestampedModel

if TYPE_CHECKING:
    from models.scenario import Scenario


class UserSettings(StrictBaseModel):
    push_to_talk: bool = False
    talk_key: str = Field(default="Space", min_length=1, max_length=32)


class User(UUIDTimestampedModel):
    google_id = fields.CharField(max_length=255, unique=True)
    onboarded = fields.BooleanField(default=False, db_default=False)
    deleted = fields.BooleanField(default=False, db_default=False)
    settings = fields.JSONField[UserSettings | dict](field_type=UserSettings, default=dict, db_default={})
    batch: fields.ManyToManyRelation[Scenario]

    class Meta(UUIDTimestampedModel.Meta):
        abstract = False
        table = "users"
