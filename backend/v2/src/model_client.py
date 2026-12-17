# 외부 모델 서버(RetinexFormer -> Real-ESRGAN)를 HTTP로 호출한다. v1과 v2가 같은 코드를 쓴다.
import os
import time

import requests

RETINEX_URL = os.getenv("RETINEX_URL", "")
REALESRGAN_URL = os.getenv("REALESRGAN_URL", "")
MODEL_TIMEOUT = float(os.getenv("MODEL_TIMEOUT", "120"))
INPUT_IMAGE_PATH = os.getenv("INPUT_IMAGE_PATH", "/app/assets/sample.png")
PROCESSING_TIME_SECONDS = float(os.getenv("PROCESSING_TIME_SECONDS", "10"))


def run_inference() -> None:
    """RETINEX_URL이 비어 있으면 sleep 시뮬레이션, 있으면 모델 서버를 순서대로 호출한다.

    결과 이미지는 저장하지 않는다. 비교 대상은 Job 생명주기이므로 성공/실패와 소요 시간만 필요하다.
    실패(연결 오류, 타임아웃, 4xx/5xx)는 예외로 전파되어 호출자의 실패 처리 로직을 탄다.
    """
    if not RETINEX_URL:
        time.sleep(PROCESSING_TIME_SECONDS)
        return

    with open(INPUT_IMAGE_PATH, "rb") as f:
        image = f.read()

    enhanced = requests.post(
        RETINEX_URL,
        files={"image": ("input.png", image, "image/png")},
        timeout=MODEL_TIMEOUT,
    )
    enhanced.raise_for_status()

    upscaled = requests.post(
        REALESRGAN_URL,
        files={"image": ("input.png", enhanced.content, "image/png")},
        data={"face_enhance": "false"},
        timeout=MODEL_TIMEOUT,
    )
    upscaled.raise_for_status()
