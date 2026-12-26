from tortoise import migrations
from tortoise.migrations import operations as ops
from tortoise.fields.base import OnDelete
from tortoise import fields

class Migration(migrations.Migration):
    dependencies = [('models', '0005_scenario_prompt')]

    initial = False

    operations = [
        ops.AddField(
            model_name='Scenario',
            name='deleted',
            field=fields.BooleanField(default=False),
        ),
        ops.AddField(
            model_name='Scenario',
            name='difficulty',
            field=fields.CharField(max_length=10),
        ),
        ops.AddField(
            model_name='Scenario',
            name='title',
            field=fields.CharField(max_length=100),
        ),
        ops.AddField(
            model_name='Scenario',
            name='user',
            field=fields.ForeignKeyField('models.User', source_field='user_id', null=True, db_constraint=True, to_field='id', related_name='scenarios', on_delete=OnDelete.SET_NULL),
        ),
    ]
