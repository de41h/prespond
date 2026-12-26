from tortoise import migrations
from tortoise.migrations import operations as ops

class Migration(migrations.Migration):
    dependencies = [('models', '0006_scenario_owners')]

    initial = False

    operations = [
        ops.RemoveField(model_name='Attempt', name='interaction_id'),
    ]
