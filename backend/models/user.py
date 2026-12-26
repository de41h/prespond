from tortoise import fields

from models.base import UUIDTimestampedModel


class User(UUIDTimestampedModel):
    google_id = fields.CharField(max_length=255, unique=True)

    class Meta(UUIDTimestampedModel.Meta):
        abstract = False
        table = "users"
