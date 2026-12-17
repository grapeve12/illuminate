# Real-ESRGAN (model service)

업스케일(Real-ESRGAN) 모델을 HTTP 서비스로 띄우는 폴더입니다.

- 기본 포트: `9001`
- 엔드포인트: `POST /upscale`
- backend는 이 서비스를 `REALESRGAN_URL`로 호출합니다.

`POST /upscale`는 폼 필드로 `face_enhance=true/false`를 받아 얼굴 보정(GFPGAN)을 선택적으로 적용합니다.

## 가중치 파일 위치

서비스는 아래 우선순위로 가중치를 찾습니다.

1) 환경변수 `REALESRGAN_WEIGHTS`에 지정된 경로
2) `./weights/{MODEL_NAME}.pth`
3) `./{MODEL_NAME}.pth`
4) 모두 없으면 공식 릴리즈에서 자동 다운로드

기본 `MODEL_NAME`은 `RealESRGAN_x4plus`입니다.

## 실행

상위 폴더의 스크립트가 환경 설치, 가중치 다운로드, 실행을 모두 처리합니다.

```bash
bash ../start.sh        # 설치 + 실행
bash ../start.sh stop   # 중지
```

이 서비스만 직접 실행하려면 (GPU는 `env/cu118.yml`, CPU는 `env/cpu.yml`):

```bash
PIP_NO_BUILD_ISOLATION=0 conda env create -f env/cu118.yml
conda activate fridai-realesrgan-cu118
uvicorn realesrgan_service:app --host 0.0.0.0 --port 9001
```

## 환경변수

- `REALESRGAN_MODEL_NAME` : 기본 `RealESRGAN_x4plus`
- `REALESRGAN_OUTSCALE` : 기본 4
- `REALESRGAN_WEIGHTS` : Real-ESRGAN 가중치 파일 경로
- `GFPGAN_MODEL_PATH` : GFPGAN 가중치 경로(기본은 공식 릴리즈 URL)
