from argparse import ArgumentParser
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection, Engine


class SchemaError(RuntimeError):
    """A database needs an explicit migration or legacy review."""


def migration_config() -> Config:
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "migrations"))
    return config


def lock_schema_change(connection: Connection) -> None:
    if connection.dialect.name == "postgresql":
        connection.execute(text("SELECT pg_advisory_xact_lock(1263091021)"))


def require_current_schema(engine: Engine) -> None:
    expected = ScriptDirectory.from_config(migration_config()).get_heads()
    with engine.connect() as connection:
        current = MigrationContext.configure(connection).get_current_heads()
    if set(current) != set(expected):
        raise SchemaError("Database revision differs from this release. Run the reviewed migration before activation.")


def migrate(engine: Engine) -> None:
    config = migration_config()
    with engine.begin() as connection:
        lock_schema_change(connection)
        current = MigrationContext.configure(connection).get_current_heads()
        inspector = inspect(connection)
        if not current:
            existing = (set(inspector.get_table_names()) - {"alembic_version"}) | set(inspector.get_view_names())
            if connection.dialect.name == "postgresql":
                existing.update(inspector.get_sequence_names())
                existing.update(inspector.get_materialized_view_names())
            if existing:
                raise SchemaError("Unversioned database has existing objects. Review the schema on a candidate before adoption.")
        config.attributes["connection"] = connection
        command.upgrade(config, "head")


def main() -> None:
    parser = ArgumentParser()
    parser.add_argument("operation", choices=("verify", "upgrade", "bootstrap-projects"))
    args = parser.parse_args()
    from app import database

    if args.operation == "upgrade":
        migrate(database.engine)
    else:
        require_current_schema(database.engine)
        if args.operation == "bootstrap-projects":
            database.bootstrap_projects()


if __name__ == "__main__":
    main()
