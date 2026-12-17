#!/usr/bin/env bash
# 모델 서버 세 개(RetinexFormer, Real-ESRGAN, 얼굴 탐지)를 설치부터 실행까지 한 번에 처리한다.
#   bash start.sh         설치(처음 한 번) + 실행
#   bash start.sh stop    중지
# 로그: logs/retinex.log, logs/realesrgan.log, logs/face.log
set -Eeuo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

# 이름 | 폴더 | 모듈 | 경로 | 포트
SERVICES=(
  "retinex|RetinexFormer|retinex_service|/enhance|9000"
  "realesrgan|Real-ESRGAN|realesrgan_service|/upscale|9001"
  "face|Face-Detection|face_service|/detect_faces|9002"
)
READY_TIMEOUT=900  # 첫 실행은 가중치 다운로드까지 기다린다 (초)

# 설치 위치. 네트워크 볼륨(RunPod의 /workspace 등)은 느리고 용량 제한이 있으니 로컬 디스크로 바꾸는 것이 좋다.
#   ML_ENV_DIR=/root/ml-env bash start.sh
export MAMBA_ROOT_PREFIX="${ML_ENV_DIR:-$PWD/.micromamba}"
MAMBA="$MAMBA_ROOT_PREFIX/micromamba"
# 기본 이미지에 깔린 Python 패키지가 섞이지 않게 한다.
unset PYTHONPATH
export PYTHONNOUSERSITE=1
# basicsr을 빌드할 때 pip이 최신 PyTorch(수 GB)를 따로 받지 않고 환경에 설치된 것을 쓰게 한다.
# (pip에서는 이 변수의 값이 0일 때 --no-build-isolation이 켜진다.)
export PIP_NO_BUILD_ISOLATION=0
mkdir -p logs "$MAMBA_ROOT_PREFIX"

die() { echo "오류: $*" >&2; exit 1; }
# 예상하지 못한 곳에서 실패해도 조용히 끝나지 않게 한다.
trap 'echo "오류: start.sh $LINENO번째 줄에서 실패했습니다: $BASH_COMMAND" >&2' ERR

is_running() {
  # 서버를 껐다 켜면 예전 번호를 다른 프로세스가 쓸 수 있으므로, 우리가 띄운 서버인지도 확인한다.
  [ -f "logs/$1.pid" ] && grep -qa "_service:app" "/proc/$(cat "logs/$1.pid")/cmdline" 2>/dev/null
}

stop() {
  local name pid
  for s in "${SERVICES[@]}"; do
    name=${s%%|*}
    if is_running "$name"; then
      pid=$(cat "logs/$name.pid")
      kill "$pid"
      for _ in {1..15}; do kill -0 "$pid" 2>/dev/null || break; sleep 1; done
      kill -9 "$pid" 2>/dev/null || true
      echo "[$name] 중지됨"
    fi
    rm -f "logs/$name.pid"
  done
}

install_env() {  # 이름, 폴더
  local yml="$2/env/$VARIANT.yml" prefix="$MAMBA_ROOT_PREFIX/envs/$1-$VARIANT"
  [ -f "$yml" ] || yml="$2/env/cpu.yml"  # 얼굴 탐지는 GPU 없이 실행한다
  # 설치가 끝까지 성공했을 때만 yml 사본을 남긴다. 중단됐거나 yml이 바뀌면 다시 설치한다.
  cmp -s "$yml" "$prefix/installed.yml" && return
  echo "[$1] 환경 설치 중 ($yml). 몇 분 걸립니다."
  rm -rf "$prefix"
  "$MAMBA" create -y -p "$prefix" -f "$yml" || {
    df -h "$MAMBA_ROOT_PREFIX" /tmp >&2
    die "[$1] 환경 설치 실패. 위쪽 오류 메시지와 남은 디스크 용량(Avail)을 확인하세요."
  }
  cp "$yml" "$prefix/installed.yml"
}

check_gpu() {  # 이 PyTorch가 실제로 GPU 연산을 할 수 있는지 확인한다.
  "$MAMBA_ROOT_PREFIX/envs/retinex-cu118/bin/python" -W ignore -c \
    "import torch; print('GPU:', torch.cuda.get_device_name(0)); torch.ones(1).cuda() + 1" \
    || die "PyTorch 2.1(CUDA 11.8)이 이 GPU에서 동작하지 않습니다. RTX 50 시리즈는 지원하지 않으니 RTX 30/40 시리즈 등을 선택하세요."
}

start() {
  local name dir module path port waited ip ext runpod
  command -v curl >/dev/null || die "curl이 필요합니다: apt-get update && apt-get install -y curl"
  if nvidia-smi >/dev/null 2>&1; then VARIANT=cu118; else VARIANT=cpu; echo "GPU가 없어 CPU로 실행합니다 (느림)."; fi

  if [ ! -x "$MAMBA" ]; then
    curl -fsSL --retry 3 -o "$MAMBA.tmp" \
      https://github.com/mamba-org/micromamba-releases/releases/latest/download/micromamba-linux-64
    chmod +x "$MAMBA.tmp" && mv "$MAMBA.tmp" "$MAMBA"
  fi
  for s in "${SERVICES[@]}"; do IFS='|' read -r name dir _ <<< "$s"; install_env "$name" "$dir"; done
  if [ "$VARIANT" = cu118 ]; then check_gpu; fi

  for s in "${SERVICES[@]}"; do
    IFS='|' read -r name dir module path port <<< "$s"
    if is_running "$name"; then echo "[$name] 이미 실행 중"; continue; fi
    # nohup: SSH 연결이 끊겨도 계속 실행한다.
    (cd "$dir" && PYTHONUNBUFFERED=1 exec nohup "$MAMBA_ROOT_PREFIX/envs/$name-$VARIANT/bin/python" \
      -m uvicorn "$module:app" --host 0.0.0.0 --port "$port") > "logs/$name.log" 2>&1 < /dev/null &
    echo $! > "logs/$name.pid"
  done

  for s in "${SERVICES[@]}"; do
    IFS='|' read -r name dir module path port <<< "$s"
    echo "[$name] 가중치 준비 및 모델 로딩 대기 중..."
    waited=0
    until curl -sf -o /dev/null "http://127.0.0.1:$port/docs"; do
      is_running "$name" || { tail -n 20 "logs/$name.log"; die "$name 실행 실패 (logs/$name.log)"; }
      [ "$waited" -lt "$READY_TIMEOUT" ] || die "$name 준비 시간 초과 (logs/$name.log)"
      sleep 2; waited=$((waited + 2))
    done
    # 다른 프로세스가 포트를 이미 쓰고 있어 응답한 경우를 걸러낸다.
    is_running "$name" || { tail -n 20 "logs/$name.log"; die "$name 실행 실패 (logs/$name.log)"; }
  done

  echo
  echo "준비 완료. FACE_URL은 frontend의 .env.local에, 나머지는 backend의 .env에 넣으세요."
  for s in "${SERVICES[@]}"; do
    IFS='|' read -r name dir module path port <<< "$s"
    # vast.ai와 RunPod은 내부 포트를 임의의 외부 포트에 연결하고, 그 번호를 환경변수로 알려준다.
    ip=${PUBLIC_IPADDR:-${RUNPOD_PUBLIC_IP:-localhost}}
    ext="VAST_TCP_PORT_$port"; runpod="RUNPOD_TCP_PORT_$port"; ext=${!ext:-${!runpod:-}}
    if [ "$ip" != localhost ] && [ -z "$ext" ]; then
      echo "# 주의: $port 포트가 외부에 열려 있지 않습니다. vast.ai는 Docker 옵션에 -p $port:$port, RunPod은 TCP 포트에 $port 를 추가하세요." >&2
    fi
    echo "${name^^}_URL=http://$ip:${ext:-$port}$path"
  done
}

case "${1:-start}" in
  start) start ;;
  stop) stop ;;
  *) die "사용법: bash start.sh [start|stop]" ;;
esac
