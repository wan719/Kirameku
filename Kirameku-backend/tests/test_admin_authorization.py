import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.api.auth import router as auth_router
from app.api.dashboard import router as dashboard_router
from app.api.github_auth import router as github_router
from app.api.snippets import router as snippets_router
from app.api.visitors import router as visitors_router
from app.deps import get_session
from app.models import GitHubUser, User
from app.utils.auth import create_token


class AdminAuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        SQLModel.metadata.create_all(self.engine)
        with Session(self.engine) as session:
            accounts = (
                User(username="owner", hashed_password="unused-fixture", is_admin=True),
                User(username="member", hashed_password="unused-fixture"),
                User(username="1", hashed_password="unused-fixture", is_admin=True),
                GitHubUser(id=1, github_id=740, login="github-fixture"),
            )
            session.add_all(accounts)
            session.commit()

        def use_test_database():
            with Session(self.engine) as session:
                yield session

        self.app = FastAPI()
        for router in (
            auth_router, dashboard_router, github_router, snippets_router, visitors_router
        ):
            self.app.include_router(router)
        self.app.dependency_overrides[get_session] = use_test_database
        self.client = TestClient(self.app)
        self.addCleanup(self.engine.dispose)
        self.addCleanup(self.client.close)

    @staticmethod
    def auth(subject, **claims):
        token = create_token({"sub": subject, **claims})
        return {"Authorization": f"Bearer {token}"}

    def test_standard_local_session_cannot_access_management(self):
        response = self.client.get("/api/snippets/admin", headers=self.auth("member", admin=False))
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.get("/api/auth/me", headers=self.auth("member", admin=False)).status_code, 200)

    def test_real_administrator_can_manage_and_revocation_takes_effect(self):
        headers = self.auth("owner", admin=True)
        self.assertEqual(self.client.get("/api/snippets/admin", headers=headers).status_code, 200)
        with Session(self.engine) as session:
            owner = session.exec(select(User).where(User.username == "owner")).one()
            owner.is_admin = False
            session.commit()
        self.assertEqual(self.client.get("/api/snippets/admin", headers=headers).status_code, 403)

    def test_authenticated_github_session_stays_in_github_account_namespace(self):
        headers = self.auth("1", type="github")
        self.assertEqual(self.client.get("/api/auth/github/me", headers=headers).status_code, 200)
        self.assertEqual(self.client.get("/api/auth/me", headers=headers).status_code, 401)
        self.assertEqual(self.client.get("/api/snippets/admin", headers=headers).status_code, 401)
        local_headers = self.auth("1", admin=True)
        self.assertEqual(self.client.get("/api/auth/me", headers=local_headers).status_code, 200)
        self.assertEqual(self.client.get("/api/auth/github/me", headers=local_headers).status_code, 401)

    def test_anonymous_visitor_cannot_manage_visitor_records_or_read_dashboard(self):
        for method, path in (
            ("GET", "/api/dashboard/stats"),
            ("GET", "/api/visitors"),
            ("DELETE", "/api/visitors/1"),
            ("DELETE", "/api/visitors"),
        ):
            with self.subTest(method=method, path=path):
                self.assertIn(self.client.request(method, path).status_code, (401, 403))
        self.assertEqual(self.client.get("/api/visitors/count").status_code, 200)
