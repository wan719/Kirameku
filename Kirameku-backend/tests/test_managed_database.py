import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import inspect
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlmodel import Session, SQLModel, create_engine, select

from app import database
from app.models import Project
from app.schema import SchemaError, migrate, require_current_schema


class ManagedDatabaseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.engine = create_engine(f"sqlite:///{Path(temp.name) / 'fixture.db'}")
        self.addCleanup(self.engine.dispose)

    def test_missing_revision_never_creates_business_tables(self):
        with self.assertRaises(SchemaError):
            require_current_schema(self.engine)
        self.assertEqual(inspect(self.engine).get_table_names(), [])

    def test_upgrade_and_seed_are_separate_and_repeatable(self):
        migrate(self.engine)
        migrate(self.engine)
        require_current_schema(self.engine)
        with self.engine.connect() as connection:
            self.assertEqual(compare_metadata(MigrationContext.configure(connection), SQLModel.metadata), [])
        with Session(self.engine) as session:
            self.assertEqual(session.exec(select(Project)).all(), [])
        with patch.object(database, "engine", self.engine):
            database.bootstrap_projects()
            database.bootstrap_projects()
        with Session(self.engine) as session:
            self.assertEqual(len(session.exec(select(Project)).all()), 3)

    def test_unversioned_business_table_is_left_intact(self):
        with self.engine.begin() as connection:
            connection.exec_driver_sql("CREATE TABLE project (id INTEGER PRIMARY KEY)")
            connection.exec_driver_sql("INSERT INTO project (id) VALUES (15)")
        with self.assertRaises(SchemaError):
            migrate(self.engine)
        self.assertEqual(inspect(self.engine).get_table_names(), ["project"])
        with self.engine.connect() as connection:
            self.assertEqual(connection.exec_driver_sql("SELECT id FROM project").scalar_one(), 15)

    def test_migration_keeps_legacy_delete_actions(self):
        migrate(self.engine)
        inspector = inspect(self.engine)
        expected = {
            "bookmark_site": {"category_id": "CASCADE"},
            "chatter_comment": {"chatter_id": "CASCADE", "parent_id": "CASCADE", "github_user_id": "SET NULL"},
            "comment": {"post_id": "CASCADE", "parent_id": "CASCADE", "github_user_id": "SET NULL"},
            "message": {"parent_id": "CASCADE", "github_user_id": "SET NULL"},
            "photo": {"album_id": "CASCADE"},
            "post": {"category_id": "SET NULL"},
            "post_tag": {"post_id": "CASCADE", "tag_id": "CASCADE"},
        }
        for table, actions in expected.items():
            with self.subTest(table=table):
                actual = {
                    foreign_key["constrained_columns"][0]: foreign_key["options"].get("ondelete")
                    for foreign_key in inspector.get_foreign_keys(table)
                }
                self.assertEqual(actual, actions)
