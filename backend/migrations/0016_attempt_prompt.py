from tortoise import migrations
from tortoise.migrations import operations as ops
from tortoise import fields

class Migration(migrations.Migration):
    dependencies = [('models', '0015_drop_duration')]

    initial = False

    operations = [
        ops.AddField(
            model_name='Attempt',
            name='prompt',
            field=fields.TextField(null=True, unique=False),
        ),
        ops.RunSQL('UPDATE attempts SET prompt = (SELECT prompt FROM scenarios WHERE scenarios.id = attempts.scenario_id)'),
        ops.AlterField(
            model_name='Attempt',
            name='prompt',
            field=fields.TextField(unique=False),
        ),
    ]
