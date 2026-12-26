from tortoise import migrations
from tortoise.migrations import operations as ops
import functools
from json import dumps, loads
from tortoise.fields.base import OnDelete
from uuid import uuid7
from tortoise import fields

class Migration(migrations.Migration):
    dependencies = [('models', '0003_users')]

    initial = False

    operations = [
        ops.CreateModel(
            name='Scenario',
            fields=[
                ('id', fields.UUIDField(primary_key=True, default=uuid7, unique=True, db_index=True)),
                ('slug', fields.CharField(unique=True, max_length=255)),
                ('emergency', fields.TextField(unique=False)),
                ('caller', fields.TextField(unique=False)),
                ('location', fields.TextField(unique=False)),
                ('facts', fields.JSONField(encoder=functools.partial(dumps, separators=(',', ':')), decoder=loads)),
                ('checklist', fields.JSONField(encoder=functools.partial(dumps, separators=(',', ':')), decoder=loads)),
                ('created_at', fields.DatetimeField(auto_now=False, auto_now_add=True)),
                ('updated_at', fields.DatetimeField(auto_now=True, auto_now_add=False)),
            ],
            options={'table': 'scenarios', 'app': 'models', 'pk_attr': 'id'},
            bases=['Model'],
        ),
        ops.RemoveField(model_name='Attempt', name='scenario'),
        ops.AddField(
            model_name='Attempt',
            name='scenario',
            field=fields.ForeignKeyField('models.Scenario', source_field='scenario_id', db_constraint=True, to_field='id', related_name='attempts', on_delete=OnDelete.RESTRICT),
        ),
    ]
