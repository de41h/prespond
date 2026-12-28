from tortoise import migrations
from tortoise.migrations import operations as ops
from tortoise.fields.base import OnDelete
from tortoise import fields

class Migration(migrations.Migration):
    dependencies = [('models', '0017_attempt_scene')]

    initial = False

    operations = [
        ops.AddField(
            model_name='Scenario',
            name='added_by',
            field=fields.ManyToManyField('models.User', unique=True, db_constraint=True, through='batches', forward_key='user_id', backward_key='scenarios_id', related_name='batch', on_delete=OnDelete.CASCADE),
        ),
    ]
