import unittest

import httpx
import jwt

from fastapi import FastAPI, HTTPException
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine

from app.api.auth import router
from app.deps import get_session
from app.models import User
from app.config import ALGORITHM, SECRET_KEY
from app.utils.auth import create_token, decode_token, hash_password


class LoginSafetyTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            session.add(User(username="fixture-owner", hashed_password=hash_password("fixture-password")))
            session.commit()

        def get_database():
            with Session(engine) as session:
                yield session

        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_session] = get_database
        self.app = app
        self.addCleanup(engine.dispose)

    def client(self, source):
        transport = httpx.ASGITransport(app=self.app, client=(source, 1000), raise_app_exceptions=False)
        return httpx.AsyncClient(transport=transport, base_url="http://fixture")

    async def test_source_has_a_bounded_login_retry_budget(self):
        async with self.client("192.0.2.10") as client:
            for _ in range(10):
                response = await client.post("/api/auth/login", json={"username": "unregistered", "password": "dummy"})
                self.assertEqual(response.status_code, 401)
            response = await client.post("/api/auth/login", json={"username": "unregistered", "password": "dummy"})
            self.assertEqual(response.status_code, 429)
            self.assertGreater(int(response.headers["Retry-After"]), 0)

        async with self.client("192.0.2.11") as other_client:
            response = await other_client.post(
                "/api/auth/login", json={"username": "fixture-owner", "password": "fixture-password"}
            )
            self.assertEqual(response.status_code, 200)

    async def test_invalid_password_beyond_bcrypt_byte_limit_is_rejected_without_server_error(self):
        async with self.client("192.0.2.12") as client:
            response = await client.post(
                "/api/auth/login", json={"username": "fixture-owner", "password": "测" * 25}
            )
            self.assertEqual(response.status_code, 401)

    def test_tokens_require_an_expiration(self):
        incomplete = jwt.encode({"sub": "fixture-owner"}, SECRET_KEY, algorithm=ALGORITHM)
        with self.assertRaises(HTTPException) as result:
            decode_token(incomplete)
        self.assertEqual(result.exception.status_code, 401)
        claims = decode_token(create_token({"sub": "fixture-owner"}))
        self.assertEqual(claims["sub"], "fixture-owner")
        self.assertIn("exp", claims)
