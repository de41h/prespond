from uuid import uuid7

from tortoise import fields
from tortoise.models import Model


class Attempt(Model):
    id = fields.UUIDField(primary_key=True, default=uuid7)
    scenario = fields.JSONField()  # copy of the scenario as played
    interaction_id = fields.CharField(max_length=255, unique=True, null=True)
    transcript = fields.JSONField(null=True)
    grade = fields.JSONField(null=True)
    feedback = fields.JSONField(null=True)
    created_at = fields.DatetimeField(auto_now_add=True)
    graded_at = fields.DatetimeField(null=True)

    class Meta(Model.Meta):
        table = "attempts"
