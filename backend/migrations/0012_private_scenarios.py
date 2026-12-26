from tortoise import migrations
from tortoise.migrations import operations as ops
from tortoise import fields

class Migration(migrations.Migration):
    dependencies = [('models', '0011_call_duration')]

    initial = False

    operations = [
        ops.AddField(
            model_name='Scenario',
            name='private',
            field=fields.BooleanField(default=True),
        ),
    ]
