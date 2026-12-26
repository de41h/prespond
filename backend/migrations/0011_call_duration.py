from tortoise import migrations
from tortoise.migrations import operations as ops
from tortoise import fields

class Migration(migrations.Migration):
    dependencies = [('models', '0010_difficulty_choices')]

    initial = False

    operations = [
        ops.AddField(
            model_name='Attempt',
            name='duration',
            field=fields.TimeDeltaField(null=True),
        ),
        ops.RemoveField(model_name='Attempt', name='seconds'),
    ]
