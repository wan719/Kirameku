from alembic import context
from sqlmodel import SQLModel

from app import models  # noqa: F401

connection = context.config.attributes.get("connection")
if connection is None:
    raise RuntimeError("Use python -m app.schema from the backend directory.")
context.configure(connection=connection, target_metadata=SQLModel.metadata)
with context.begin_transaction():
    context.run_migrations()
