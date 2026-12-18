import os
import threading
import time

import cv2
import numpy as np
from fastapi import FastAPI, UploadFile, File, Form
from starlette.responses import Response

import torch
from basicsr.archs.rrdbnet_arch import RRDBNet
from realesrgan import RealESRGANer
from gfpgan import GFPGANer  # face_enhance 용

app = FastAPI()

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
MODEL_NAME = os.getenv("REALESRGAN_MODEL_NAME", "RealESRGAN_x4plus")

# 공식 릴리즈 가중치. 로컬에 파일이 없으면 자동으로 내려받는다.
WEIGHTS_URLS = {
    "RealESRGAN_x4plus": "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth",
    "RealESRNet_x4plus": "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.1/RealESRNet_x4plus.pth",
}

# 업스케일 배율, 기본 4
OUTSCALE = float(os.getenv("REALESRGAN_OUTSCALE", "4"))

# GFPGAN 모델 경로 (기본값은 GitHub URL, 없으면 자동 다운로드)
GFPGAN_MODEL_PATH = os.getenv(
    "GFPGAN_MODEL_PATH",
    "https://github.com/TencentARC/GFPGAN/releases/download/v1.3.0/GFPGANv1.3.pth",
)

print(f"[RealESRGAN] device={DEVICE}, model_name={MODEL_NAME}")
print(f"[RealESRGAN] OUTSCALE={OUTSCALE}")
print(f"[RealESRGAN] GFPGAN_MODEL_PATH={GFPGAN_MODEL_PATH}")


# -------------------------
# RealESRGAN upsampler 초기화
# -------------------------
def create_upsampler():
    if MODEL_NAME not in WEIGHTS_URLS:
        raise ValueError(
            f"현재 서비스는 {MODEL_NAME} 대신 RealESRGAN_x4plus 만 지원한다."
        )

    # inference_realesrgan.py와 동일한 RRDBNet 구조
    model = RRDBNet(
        num_in_ch=3,
        num_out_ch=3,
        num_feat=64,
        num_block=23,
        num_grow_ch=32,
        scale=4,
    )
    netscale = 4

    # 가중치 경로: 환경변수 > ./weights/{MODEL_NAME}.pth > ./{MODEL_NAME}.pth > 공식 URL
    model_path_env = os.getenv("REALESRGAN_WEIGHTS", "").strip()
    candidates = []
    if model_path_env:
        candidates.append(model_path_env)

    candidates.append(f"./weights/{MODEL_NAME}.pth")
    candidates.append(f"./{MODEL_NAME}.pth")

    model_path = None
    for p in candidates:
        if p and os.path.isfile(p):
            model_path = p
            break

    if model_path is None:
        model_path = WEIGHTS_URLS[MODEL_NAME]  # URL이면 RealESRGANer가 자동 다운로드

    print(f"[RealESRGAN] weights = {model_path}")

    upsampler = RealESRGANer(
        scale=netscale,
        model_path=model_path,
        model=model,
        tile=0,
        tile_pad=10,
        pre_pad=0,
        half=(DEVICE == "cuda"),
        device=DEVICE,
    )
    return upsampler


UPSAMPLER = create_upsampler()

# UPSAMPLER는 처리 중인 이미지를 객체 안에 저장하므로, 동시에 실행하면 요청끼리 이미지가 섞인다.
gpu_lock = threading.Lock()

# -------------------------
# 구간별 시간 측정
# -------------------------
gpu_seconds = 0.0
gpu_started = 0.0


def _now() -> float:
    """GPU에 맡긴 작업이 끝날 때까지 기다린 뒤의 시각. 기다리지 않으면 GPU 시간이 짧게 잡힌다."""
    if DEVICE == "cuda":
        torch.cuda.synchronize()
    return time.perf_counter()


def _gpu_start(*_) -> None:
    global gpu_started
    gpu_started = _now()


def _gpu_end(*_) -> None:
    global gpu_seconds
    gpu_seconds += _now() - gpu_started


UPSAMPLER.model.register_forward_pre_hook(_gpu_start)
UPSAMPLER.model.register_forward_hook(_gpu_end)


# -------------------------
# GFPGAN face_enhancer 초기화
# -------------------------
FACE_ENHANCER = None
try:
    print("[RealESRGAN] Initializing GFPGAN face enhancer...")
    FACE_ENHANCER = GFPGANer(
        model_path=GFPGAN_MODEL_PATH,  # URL이면 자동 다운로드
        upscale=OUTSCALE,
        arch="clean",
        channel_multiplier=2,
        bg_upsampler=UPSAMPLER,       # 배경 업스케일은 Real-ESRGAN이 담당
    )
    print("[RealESRGAN] GFPGAN face enhancer ready.")
except Exception as e:
    # GFPGAN 실패해도 서비스 자체는 돌아가게
    FACE_ENHANCER = None
    print(f"[RealESRGAN] WARNING: GFPGAN init failed: {e}. face_enhance 사용 불가.")


def run_realesrgan_bgr(img_bgr: np.ndarray, use_face_enhance: bool) -> np.ndarray:
    """
    입력/출력: BGR OpenCV 이미지 (uint8)

    use_face_enhance == True 이고 FACE_ENHANCER 존재하면:
      GFPGANer.enhance(..., paste_back=True) 사용해서
      얼굴은 GFPGAN 복원, 배경은 Real-ESRGAN 업스케일
    그 외에는 기존 RealESRGANer.enhance만 사용
    """
    if use_face_enhance and FACE_ENHANCER is not None:
        # returns: cropped_faces, restored_faces, restored_img
        _, _, output = FACE_ENHANCER.enhance(
            img_bgr,
            has_aligned=False,
            only_center_face=False,
            paste_back=True,
        )
    else:
        output, _ = UPSAMPLER.enhance(img_bgr, outscale=OUTSCALE)

    return output


@app.post("/upscale")
def upscale(
    image: UploadFile = File(...),
    face_enhance: bool = Form(True),  # 프론트에서 넘겨주는 flag, 기본 True
):
    """
    worker/pipeline.py 의 _call_image_model 이 기대하는 프로토콜:
      - multipart/form-data 로 "image" 필드에 파일이 담겨 옴
      - 선택적으로 face_enhance 필드(True/False)
      - 응답은 처리된 이미지를 PNG 바이너리로 반환
    """
    # async def가 아니므로 요청마다 다른 스레드에서 실행된다.
    # GPU 구간만 하나씩 실행하고, 그동안 다른 요청은 PNG 해제와 압축을 한다.
    global gpu_seconds
    data = image.file.read()
    t0 = time.perf_counter()
    arr = np.frombuffer(data, np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        return Response(status_code=400, content=b"invalid image")

    t1 = time.perf_counter()
    with gpu_lock:
        t2 = time.perf_counter()
        gpu_seconds = 0.0
        out = run_realesrgan_bgr(img, use_face_enhance=face_enhance)
        gpu = gpu_seconds
        t3 = time.perf_counter()

    ok, buf = cv2.imencode(".png", out)
    if not ok:
        return Response(status_code=500, content=b"encode error")

    t4 = time.perf_counter()
    print(
        f"[TIMING] upscale {img.shape[1]}x{img.shape[0]}  해제 {t1 - t0:.3f}s  대기 {t2 - t1:.3f}s  GPU {gpu:.3f}s"
        f"  전후처리 {t3 - t2 - gpu:.3f}s  압축 {t4 - t3:.3f}s  합계 {t4 - t0:.3f}s"
    )
    return Response(content=buf.tobytes(), media_type="image/png")
