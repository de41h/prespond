from tortoise import migrations
from tortoise.migrations import operations as ops
import functools
from json import dumps, loads
from tortoise import fields

async def copy_scenes(apps, schema_editor):
    Attempt = apps.get_model('models.Attempt')
    for attempt in await Attempt.all().using_db(schema_editor.client).select_related('scenario'):
        scene = {'title': attempt.scenario.title, 'difficulty': attempt.scenario.difficulty, 'prompt': attempt.prompt}
        await Attempt.filter(id=attempt.id).using_db(schema_editor.client).update(scene=scene)

class Migration(migrations.Migration):
    dependencies = [('models', '0016_attempt_prompt')]

    initial = False

    operations = [
        ops.AddField(
            model_name='Attempt',
            name='scene',
            field=fields.JSONField(null=True, encoder=functools.partial(dumps, separators=(',', ':')), decoder=loads),
        ),
        ops.RunPython(copy_scenes),
        ops.AlterField(
            model_name='Attempt',
            name='scene',
            field=fields.JSONField(encoder=functools.partial(dumps, separators=(',', ':')), decoder=loads),
        ),
        ops.RemoveField(model_name='Attempt', name='prompt'),
    ]
