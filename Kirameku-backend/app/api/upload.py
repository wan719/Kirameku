import uuid
from io import BytesIO

import oss2
from fastapi import APIRouter, UploadFile, File, HTTPException, Depends
from PIL import Image, ImageSequence
from starlette.concurrency import run_in_threadpool

from app.deps import get_current_admin
from app.config import (
    OSS_ACCESS_KEY_ID,
    OSS_ACCESS_KEY_SECRET,
    OSS_BUCKET_NAME,
    OSS_ENDPOINT,
    OSS_CUSTOM_DOMAIN,
    OSS_PREFIX,
)

router = APIRouter(prefix="/api/upload", tags=["上传"])

IMAGE_FORMATS = {
    "JPEG": ("image/jpeg", "jpg"),
    "PNG": ("image/png", "png"),
    "WEBP": ("image/webp", "webp"),
    "GIF": ("image/gif", "gif"),
}
ALLOWED_TYPES = {media_type for media_type, _ in IMAGE_FORMATS.values()}
MAX_SIZE = 10 * 1024 * 1024
MAX_PIXELS = 25_000_000
MAX_TOTAL_PIXELS = 50_000_000
MAX_FRAMES = 240


def _get_bucket():
    auth = oss2.Auth(OSS_ACCESS_KEY_ID, OSS_ACCESS_KEY_SECRET)
    return oss2.Bucket(auth, OSS_ENDPOINT, OSS_BUCKET_NAME)


def _validate_image(content: bytes, content_type: str | None) -> tuple[str, str, str]:
    try:
        with Image.open(BytesIO(content), formats=tuple(IMAGE_FORMATS)) as image:
            image_format = IMAGE_FORMATS.get(image.format)
            if image_format is None:
                raise HTTPException(415, "不支持的图片类型")
            media_type, extension = image_format
            if content_type != media_type:
                raise HTTPException(415, "文件内容与图片类型不匹配")
            width, height = image.size
            if width * height > MAX_PIXELS:
                raise HTTPException(400, "图片像素超过限制")
            image.verify()

        # Verify checks format integrity. Decoding also catches truncated image data.
        with Image.open(BytesIO(content), formats=tuple(IMAGE_FORMATS)) as image:
            total_pixels = 0
            for count, frame in enumerate(ImageSequence.Iterator(image), 1):
                frame_pixels = frame.width * frame.height
                total_pixels += frame_pixels
                if count > MAX_FRAMES or frame_pixels > MAX_PIXELS or total_pixels > MAX_TOTAL_PIXELS:
                    raise HTTPException(400, "图片帧数或像素超过限制")
                frame.load()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise HTTPException(400, "无法读取有效的图片") from exc

    orientation = "landscape" if width >= height else "portrait"
    return media_type, extension, orientation


@router.post("/image")
async def upload_image(
    file: UploadFile = File(...),
    _: dict = Depends(get_current_admin),
):
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(415, "不支持的图片类型")

    content = await file.read(MAX_SIZE + 1)
    if len(content) > MAX_SIZE:
        raise HTTPException(413, "文件大小不能超过 10MB")

    media_type, extension, orientation = await run_in_threadpool(
        _validate_image, content, file.content_type
    )
    oss_key = f"{OSS_PREFIX}{uuid.uuid4().hex}.{extension}"
    await run_in_threadpool(
        _get_bucket().put_object, oss_key, content, headers={"Content-Type": media_type}
    )
    return {"url": f"{OSS_CUSTOM_DOMAIN}/{oss_key}", "orientation": orientation}
