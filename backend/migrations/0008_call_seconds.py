from tortoise import migrations
from tortoise.migrations import operations as ops
from tortoise import fields

class Migration(migrations.Migration):
    dependencies = [('models', '0007_drop_interaction_id')]

    initial = False

    operations = [
        ops.AddField(
            model_name='Attempt',
            name='seconds',
            field=fields.IntField(null=True),
        ),
    ]
