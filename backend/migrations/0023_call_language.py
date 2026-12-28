from tortoise import migrations
from tortoise.migrations import operations as ops
from models.attempt import Language
from tortoise import fields

class Migration(migrations.Migration):
    dependencies = [('models', '0022_deleted_users')]

    initial = False

    operations = [
        ops.AddField(
            model_name='Attempt',
            name='language',
            field=fields.CharEnumField(default=Language.ENGLISH, description='BENGALI: bn-IN\nENGLISH: en-IN\nGUJARATI: gu-IN\nHINDI: hi-IN\nKANNADA: kn-IN\nMALAYALAM: ml-IN\nMARATHI: mr-IN\nODIA: or-IN\nPUNJABI: pa-IN\nTAMIL: ta-IN\nTELUGU: te-IN', db_default=Language.ENGLISH, enum_type=Language, max_length=5),
        ),
    ]
