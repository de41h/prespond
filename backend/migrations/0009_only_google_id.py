from tortoise import migrations
from tortoise.migrations import operations as ops

class Migration(migrations.Migration):
    dependencies = [('models', '0008_call_seconds')]

    initial = False

    operations = [
        ops.RemoveField(model_name='User', name='email'),
        ops.RemoveField(model_name='User', name='name'),
    ]
