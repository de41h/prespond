from uuid import uuid7

from pydantic import BaseModel, ConfigDict
from tortoise import fields
from tortoise.models import Model


class UUIDTimestampedModel(Model):
    id = fields.UUIDField(primary_key=True, default=uuid7)
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta(Model.Meta):
        abstract = True


class StrictBaseModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
