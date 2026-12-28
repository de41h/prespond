from tortoise import migrations
from tortoise.migrations import operations as ops
from tortoise import fields
from tortoise.indexes import Index

class SetDefault(ops.AlterField):
    # SQLite, which only the tests use, would rebuild the table, and that fails once attempts refer to it.
    async def database_forward(self, app_label, old_state, new_state, state_editor=None):
        if state_editor and state_editor.client.capabilities.dialect == "postgres": await super().database_forward(app_label, old_state, new_state, state_editor)

    async def database_backward(self, app_label, old_state, new_state, state_editor=None):
        if state_editor and state_editor.client.capabilities.dialect == "postgres": await super().database_backward(app_label, old_state, new_state, state_editor)


class Migration(migrations.Migration):
    dependencies = [('models', '0019_onboarded')]

    initial = False

    operations = [
        ops.AddIndex(
            model_name='Attempt',
            index=Index(fields=['user_id', 'created_at']),
        ),
        ops.AddIndex(
            model_name='Attempt',
            index=Index(fields=['scenario_id']),
        ),
        ops.AddIndex(
            model_name='Attempt',
            index=Index(fields=['started_at']),
        ),
        SetDefault(
            model_name='Scenario',
            name='deleted',
            field=fields.BooleanField(default=False, db_default=False),
        ),
        SetDefault(
            model_name='Scenario',
            name='private',
            field=fields.BooleanField(default=True, db_default=True),
        ),
        # Tortoise builds this table itself, so its index can't be set on a model.
        ops.RunSQL('CREATE INDEX "idx_batches_user_id" ON "batches" ("user_id")', reverse_sql='DROP INDEX "idx_batches_user_id"'),
    ]
