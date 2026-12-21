import unittest
from io import BytesIO
from unittest.mock import Mock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from app.api import upload
from app.deps import get_current_admin


class UploadValidationTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(upload.router)
        app.dependency_overrides[get_current_admin] = lambda: {"sub": "test", "admin": True}
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    @staticmethod
    def png():
        encoded = BytesIO()
        with Image.new("RGB", (1, 2)) as image:
            image.save(encoded, format="PNG")
        return encoded.getvalue()

    def test_rejects_invalid_and_unaccepted_formats_without_storing(self):
        with patch.object(upload, "_get_bucket") as storage:
            for name, content, media_type in (
                ("fixture.png", b"not an image", "image/png"),
                ("fixture.jpg", self.png(), "image/jpeg"),
                ("fixture.svg", b'<svg xmlns="http://www.w3.org/2000/svg"/>', "image/svg+xml"),
            ):
                with self.subTest(media_type=media_type):
                    response = self.client.post(
                        "/api/upload/image", files={"file": (name, content, media_type)}
                    )
                    self.assertIn(response.status_code, (400, 415))
            storage.assert_not_called()

    def test_rejects_images_above_the_byte_limit(self):
        with patch.object(upload, "MAX_SIZE", 8), patch.object(upload, "_get_bucket") as storage:
            response = self.client.post(
                "/api/upload/image", files={"file": ("fixture.png", self.png(), "image/png")}
            )
            self.assertIn(response.status_code, (400, 413))
            storage.assert_not_called()

    def test_stored_extension_and_type_come_from_the_decoded_image(self):
        bucket = Mock()
        content = self.png()
        with patch.object(upload, "_get_bucket", return_value=bucket):
            response = self.client.post(
                "/api/upload/image", files={"file": ("renamed.txt", content, "image/png")}
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["orientation"], "portrait")
        key, data = bucket.put_object.call_args.args
        self.assertTrue(key.endswith(".png"))
        self.assertEqual(data, content)
        self.assertEqual(bucket.put_object.call_args.kwargs["headers"]["Content-Type"], "image/png")
