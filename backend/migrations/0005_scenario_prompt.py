from tortoise import migrations
from tortoise.migrations import operations as ops

class Migration(migrations.Migration):
    dependencies = [('models', '0004_scenarios')]

    initial = False

    operations = [
        ops.RenameField(
            model_name='Scenario',
            old_name='caller',
            new_name='prompt',
        ),
        ops.RemoveField(model_name='Scenario', name='checklist'),
        ops.RemoveField(model_name='Scenario', name='emergency'),
        ops.RemoveField(model_name='Scenario', name='facts'),
        ops.RemoveField(model_name='Scenario', name='location'),
    ]
