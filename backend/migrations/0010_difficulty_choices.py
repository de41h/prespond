from tortoise import migrations
from tortoise.migrations import operations as ops
from models.scenario import Difficulty
from tortoise import fields

class Migration(migrations.Migration):
    dependencies = [('models', '0009_only_google_id')]

    initial = False

    operations = [
        ops.AlterField(
            model_name='Scenario',
            name='difficulty',
            field=fields.CharEnumField(description='EASY: easy\nMEDIUM: medium\nHARD: hard', enum_type=Difficulty, max_length=10),
        ),
    ]
