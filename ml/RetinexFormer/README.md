# RetinexFormer (model service)

저조도 개선(RetinexFormer) 모델을 HTTP 서비스로 띄우는 폴더입니다.

- 기본 포트: `9000`
- 엔드포인트: `POST /enhance`
- backend는 이 서비스를 `RETINEX_URL`로 호출합니다.

## 모델과 가중치

- 모델 정의: `retinexformer_arch.py` ([공식 저장소](https://github.com/caiyuanhao1998/Retinexformer)의 파일, MIT)
- 가중치: `pretrained_weights/LOL_v2_real.pth`가 없으면 [공식 Hugging Face](https://huggingface.co/CaiYuanhao/Retinexformer)에서 자동으로 내려받습니다.

## 실행

상위 폴더의 스크립트가 환경 설치, 가중치 다운로드, 실행을 모두 처리합니다.

```bash
bash ../start.sh        # 설치 + 실행
bash ../start.sh stop   # 중지
```

이 서비스만 직접 실행하려면 (GPU는 `env/cu118.yml`, CPU는 `env/cpu.yml`):

```bash
PIP_NO_BUILD_ISOLATION=0 conda env create -f env/cu118.yml
conda activate fridai-retinexformer-cu118
uvicorn retinex_service:app --host 0.0.0.0 --port 9000
```

## 환경변수

- `RETINEX_GPUS` : 멀티 GPU 사용 설정(있으면 그대로 전달)
- `RETINEX_SELF_ENSEMBLE` : self-ensemble 사용 여부(기본: 꺼짐)
