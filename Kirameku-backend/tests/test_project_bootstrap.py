import unittest
from unittest.mock import patch

from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine, select

from app import database
from app.models import Project, SiteConfig


class ProjectBootstrapTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        self.engine_patch = patch.object(database, "engine", self.engine)
        self.engine_patch.start()

    def tearDown(self):
        self.engine_patch.stop()
        self.engine.dispose()

    def test_seeds_empty_database_once_and_respects_deletions(self):
        database.init_db()
        with Session(self.engine) as session:
            projects = session.exec(select(Project)).all()
            self.assertEqual(len(projects), 3)
            self.assertEqual(projects[0].link_live, "https://internpilot.com.cn/")
            session.delete(projects[0])
            session.commit()

        database.init_db()
        with Session(self.engine) as session:
            self.assertEqual(len(session.exec(select(Project)).all()), 2)
            self.assertIsNotNone(session.exec(
                select(SiteConfig).where(SiteConfig.key == "projects_bootstrapped_v1")
            ).first())

    def test_existing_projects_are_preserved(self):
        database.SQLModel.metadata.create_all(self.engine)
        with Session(self.engine) as session:
            session.add(Project(name="已有项目", slug="existing"))
            session.commit()

        database.init_db()
        with Session(self.engine) as session:
            self.assertEqual(
                [project.slug for project in session.exec(select(Project)).all()],
                ["existing"],
            )


if __name__ == "__main__":
    unittest.main()
