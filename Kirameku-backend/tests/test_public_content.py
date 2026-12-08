import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.api.router import api_router
from app.deps import get_session
from app.models import Chatter, ChatterComment, Comment, Message, Post, User
from app.utils.auth import create_token


class PublicContentTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        SQLModel.metadata.create_all(self.engine)
        with Session(self.engine) as session:
            session.add_all([
                User(username="fixture-admin", hashed_password="unused", is_admin=True),
                Post(id=1, title="Published fixture", slug="admin", status="published"),
                Post(id=2, title="Draft fixture", slug="draft-fixture"),
                Chatter(id=1, content="Published fixture", status="published"),
                Chatter(id=2, content="Draft fixture"),
                Comment(id=1, post_id=1, status="pending", content="Fixture"),
                Comment(id=2, post_id=2, status="approved", content="Fixture"),
                ChatterComment(id=1, chatter_id=1, status="pending", content="Fixture"),
                ChatterComment(id=2, chatter_id=2, status="approved", content="Fixture"),
                Message(id=1, content="Approved fixture", ip="192.0.2.1", status="approved"),
                Message(id=2, content="Pending fixture", status="pending"),
            ])
            session.commit()

        def test_session():
            with Session(self.engine) as session:
                yield session

        app = FastAPI()
        app.include_router(api_router)
        app.dependency_overrides[get_session] = test_session
        self.client = TestClient(app)
        self.addCleanup(self.engine.dispose)
        self.addCleanup(self.client.close)
        token = create_token({"sub": "fixture-admin", "admin": True})
        self.admin = {"Authorization": f"Bearer {token}"}

    def test_public_posts_lists_counts_and_details_only_show_published(self):
        self.assertEqual([item["id"] for item in self.client.get("/api/posts").json()], [1])
        self.assertEqual(self.client.get("/api/posts?status=draft").json(), [])
        self.assertEqual(self.client.get("/api/posts/count?status=draft").json(), {"count": 0})
        for path in ("/api/posts/draft-fixture", "/api/posts/detail/2", "/api/comments/post/2"):
            self.assertEqual(self.client.get(path).status_code, 404, path)
        self.assertEqual(self.client.get("/api/posts/detail/1").status_code, 200)
        self.assertEqual(self.client.get("/api/posts/admin").json()["id"], 1)

    def test_public_chatters_ignore_unpublished_records_and_comments(self):
        self.assertEqual(self.client.get("/api/chatters/count?status=draft").json(), {"count": 0})
        self.assertEqual(self.client.get("/api/chatters/2").status_code, 404)
        self.assertEqual(self.client.get("/api/chatters/2/comments").status_code, 404)
        self.assertEqual(self.client.get("/api/chatters/1").status_code, 200)

    def test_admin_routes_can_access_drafts(self):
        self.assertEqual(
            [item["id"] for item in self.client.get("/api/posts/admin/list?status=draft", headers=self.admin).json()],
            [2],
        )
        self.assertEqual(self.client.get("/api/posts/admin/count?status=draft", headers=self.admin).json(), {"count": 1})
        self.assertEqual(self.client.get("/api/posts/admin/detail/2", headers=self.admin).status_code, 200)
        self.assertEqual(self.client.get("/api/chatters/admin/2", headers=self.admin).status_code, 200)
        self.assertIn(self.client.get("/api/posts/admin/list").status_code, (401, 403))

    def test_public_reactions_do_not_access_hidden_rows(self):
        for path in (
            "/api/posts/2/like", "/api/comments/1/like", "/api/comments/2/like",
            "/api/chatters/2/like", "/api/chatters/comments/1/like",
            "/api/chatters/comments/2/like", "/api/messages/2/like",
        ):
            self.assertEqual(self.client.post(path).status_code, 404, path)

    def test_public_messages_do_not_serialize_recorded_ip(self):
        self.assertNotIn("ip", self.client.get("/api/messages").json()[0])
        self.assertNotIn("ip", self.client.post("/api/messages/1/like").json())
        result = self.client.get("/api/messages/admin", headers=self.admin)
        self.assertTrue(any(row.get("ip") == "192.0.2.1" for row in result.json()))
