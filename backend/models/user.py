from typing import TYPE_CHECKING

from tortoise import fields

from models.base import UUIDTimestampedModel

if TYPE_CHECKING:
    from models.scenario import Scenario


class User(UUIDTimestampedModel):
    google_id = fields.CharField(max_length=255, unique=True)
    onboarded = fields.BooleanField(default=False, db_default=False)
    batch: fields.ManyToManyRelation[Scenario]

    class Meta(UUIDTimestampedModel.Meta):
        abstract = False
        table = "users"
