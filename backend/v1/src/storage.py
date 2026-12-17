# 이미지를 로컬 폴더에 저장한다. DB에는 save()가 돌려준 URI만 기록한다.
import os
import uuid
from pathlib import Path

IMAGE_DIR = Path(os.getenv("IMAGE_DIR", "images"))
IMAGE_DIR.mkdir(parents=True, exist_ok=True)


def save(image: bytes) -> str:
    name = f"{uuid.uuid4().hex}.png"
    (IMAGE_DIR / name).write_bytes(image)
    return f"/images/{name}"


def load(uri: str) -> bytes:
    return (IMAGE_DIR / Path(uri).name).read_bytes()
