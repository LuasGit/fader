from alembic import context

from app import models
from app.db import engine


def run_migrations():
    if context.is_offline_mode():
        context.configure(dialect_name="postgresql", target_metadata=models.Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
        return

    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=models.Base.metadata)
        with context.begin_transaction():
            context.run_migrations()


run_migrations()

