"""Alembic environment. The connection is supplied by gst_sahayak.db.migrate."""

from alembic import context

config = context.config
connection = config.attributes.get("connection")


def run_migrations() -> None:
    if connection is None:
        raise RuntimeError("Run migrations through gst_sahayak.db.migrate.upgrade_to_head().")
    context.configure(connection=connection, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


run_migrations()
