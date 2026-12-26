from tortoise import migrations
from tortoise.migrations import operations as ops

class Migration(migrations.Migration):
    dependencies = [('models', '0014_call_ended_at')]

    initial = False

    operations = [
        ops.RemoveField(model_name='Attempt', name='duration'),
    ]
