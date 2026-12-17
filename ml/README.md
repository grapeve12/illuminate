# Model Service

저조도 이미지 복원 웹 서비스에 필요한 세 가지 ML 모델을 서빙합니다.
1. 저조도 복원 모델 `RetinexFormer`
2. 업스케일링 모델 `Real-ESRGAN`
3. 얼굴 탐지 모델 `InsightFace` (CPU)

## 배포 환경 (RunPod)

| 환경 변수    | 값                         | 추가 설정                            |
| -------- | ------------------------- | -------------------------------- |
| Workload | PyTorch-2.8.0 CUDA 12.8.1 | Exposed TCP ports `9000`, `9001`, `9002` |
| GPU      | EU-RO-1 RTX4090           | x 1                              |
| Storage  | Container dist 50GB       | Network Volume 40GB `/workspace` |

## 실행

Pod를 생성한 다음 작업 폴더를 불러옵니다.
```
cd /workspace && git clone https://github.com/grapeve12/illuminate.git && cd illuminate/ml
```

아래 명령어 중 하나를 선택하여 모델 엔드포인트를 실행합니다.

1. **컨테이너 디스크에 설치**: 빠르지만 Pod를 껐다 켤 때마다 환경을 다시 설치합니다.
```bash
ML_ENV_DIR=/root/ml-env bash start.sh
```

2. **볼륨에 설치**: 상대적으로 느리지만 재설치 비용이 없습니다. 볼륨 40GB 크기를 권장합니다.
```bash
bash start.sh
```

tmux를 설치하여 각 모델의 HTTP 로그를 분할창으로 조회할 수 있습니다.
```
apt-get update && apt-get install -y tmux    # 없을 때만
cd /workspace/illuminate/ml
tmux new-session -s logs 'tail -f logs/retinex.log' \; split-window -h 'tail -f logs/realesrgan.log' \; split-window -h 'tail -f logs/face.log' \; select-layout even-horizontal
```

`http://<RUNPOD_PUBLIC_IP>:<MAPPED_PORT>/docs`에 접속하여 엔드포인트를 실험할 수 있습니다.