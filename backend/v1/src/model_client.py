# 외부 모델 서버(RetinexFormer -> Real-ESRGAN)를 HTTP로 호출한다. v1과 v2가 같은 코드를 쓴다.
import os
import time
from pathlib import Path

import requests

RETINEX_URL = os.getenv("RETINEX_URL", "")
REALESRGAN_URL = os.getenv("REALESRGAN_URL", "")
MODEL_TIMEOUT = float(os.getenv("MODEL_TIMEOUT", "120"))

INPUT_IMAGE_PATH = os.getenv("INPUT_IMAGE_PATH", "/app/assets/sample.png")
PROCESSING_TIME_SECONDS = float(os.getenv("PROCESSING_TIME_SECONDS", "10"))


def read_sample() -> bytes:
    """이미지 없이 만든 Job(벤치마크)이 쓸 샘플. 시뮬레이션에서는 파일이 없어도 된다."""
    return Path(INPUT_IMAGE_PATH).read_bytes() if RETINEX_URL else b""


def enhance(image: bytes) -> bytes:
    """RetinexFormer로 밝기를 개선한다. RETINEX_URL이 없으면 대기만 하고 입력을 그대로 돌려준다."""
    if not RETINEX_URL:
        time.sleep(PROCESSING_TIME_SECONDS)
        return image
    return _call(RETINEX_URL, image)


def upscale(image: bytes) -> bytes:
    """Real-ESRGAN으로 해상도를 4배 높인다. RETINEX_URL이 없으면 입력을 그대로 돌려준다."""
    if not RETINEX_URL:
        return image
    return _call(REALESRGAN_URL, image, {"face_enhance": "false"})


def _call(url: str, image: bytes, data: dict[str, str] | None = None) -> bytes:
    """실패(연결 오류, 타임아웃, 4xx/5xx)는 예외로 전파되어 호출자의 실패 처리 로직을 탄다."""
    response = requests.post(
        url,
        files={"image": ("input.png", image, "image/png")},
        data=data,
        timeout=MODEL_TIMEOUT,
    )
    response.raise_for_status()
    return response.content
