"""Executed in the candidate Django image before production migration."""
from django.db import connection, migrations
from django.db.migrations.executor import MigrationExecutor

executor = MigrationExecutor(connection)
for migration, backwards in executor.migration_plan(executor.loader.graph.leaf_nodes()):
    for op in migration.operations:
        if not backwards and isinstance(op, migrations.AddField) and op.field.null and not op.field.unique:
            continue
        raise RuntimeError(f"{migration}: {type(op).__name__} requires a coordinated mirror migration")
