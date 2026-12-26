from tortoise import migrations
from tortoise.migrations import operations as ops
from tortoise.fields.base import OnDelete
from uuid import uuid7
from tortoise import fields

class Migration(migrations.Migration):
    dependencies = [('models', '0002_visitor_limits')]

    initial = False

    operations = [
        ops.CreateModel(
            name='User',
            fields=[
                ('id', fields.UUIDField(primary_key=True, default=uuid7, unique=True, db_index=True)),
                ('google_id', fields.CharField(unique=True, max_length=255)),
                ('email', fields.CharField(max_length=320)),
                ('name', fields.CharField(max_length=255)),
                ('created_at', fields.DatetimeField(auto_now=False, auto_now_add=True)),
                ('updated_at', fields.DatetimeField(auto_now=True, auto_now_add=False)),
            ],
            options={'table': 'users', 'app': 'models', 'pk_attr': 'id'},
            bases=['Model'],
        ),
        ops.AddField(
            model_name='Attempt',
            name='user',
            field=fields.ForeignKeyField('models.User', source_field='user_id', db_constraint=True, to_field='id', related_name='attempts', on_delete=OnDelete.CASCADE),
        ),
        ops.RemoveField(model_name='Attempt', name='visitor_id'),
    ]
