#!/usr/bin/env bash
# EC2(Ubuntu)에서 백엔드 v1, v2를 설치부터 실행까지 한 번에 처리한다.
#   bash deploy.sh         Docker 설치(처음 한 번) + 빌드 + 실행. 코드를 받은 뒤 다시 실행하면 업데이트된다.
#   bash deploy.sh stop    중지 (DB와 이미지는 남는다)
# 처음 실행하면 v1/.env, v2/.env를 만들고 멈춘다. 모델 주소와 S3 버킷을 채운 뒤 다시 실행한다.
# 로그: cd v2 && sudo docker compose logs -f api worker
set -Eeuo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

# 버전 | API 포트 | DB 포트
VERSIONS=(
  "v1|8000|5432"
  "v2|8001|5433"
)

die() { echo "오류: $*" >&2; exit 1; }
trap 'echo "오류: deploy.sh $LINENO번째 줄에서 실패했습니다: $BASH_COMMAND" >&2' ERR

if [ "${1:-}" = "stop" ]; then
  for entry in "${VERSIONS[@]}"; do
    IFS='|' read -r version _ _ <<< "$entry"
    (cd "$version" && sudo docker compose down)
  done
  exit 0
fi

# 1. Docker (공식 설치 스크립트, compose 플러그인 포함)
if ! command -v docker >/dev/null; then
  echo "Docker 설치 중..."
  curl -fsSL https://get.docker.com | sudo sh
fi

# 2. .env (없으면 만들고 멈춘다)
created=()
for entry in "${VERSIONS[@]}"; do
  IFS='|' read -r version api_port db_port <<< "$entry"
  [ -f "$version/.env" ] && continue
  cat > "$version/.env" <<EOF
POSTGRES_PASSWORD=$(openssl rand -hex 16)

# ml/start.sh가 출력한 주소. 빈 값이면 모델을 호출하지 않는 시뮬레이션 모드로 동작한다.
RETINEX_URL=
REALESRGAN_URL=

# 이미지를 저장할 S3 버킷 이름. 빈 값이면 EC2의 Docker 볼륨에 저장한다.
S3_BUCKET=

API_PORT=$api_port
POSTGRES_PORT=$db_port
EOF
  created+=("$version/.env")
done
if [ ${#created[@]} -gt 0 ]; then
  echo "${created[*]} 파일을 만들었습니다. RETINEX_URL, REALESRGAN_URL, S3_BUCKET을 채운 뒤 다시 실행하세요."
  exit 0
fi

# 3. EC2 정보 (IMDSv2): 리전은 boto3가 S3 주소를 만들 때 쓴다.
imds() {
  local token
  token=$(curl -sf -m 2 -X PUT http://169.254.169.254/latest/api/token \
    -H "X-aws-ec2-metadata-token-ttl-seconds: 60") || return 1
  curl -sf -m 2 -H "X-aws-ec2-metadata-token: $token" "http://169.254.169.254/latest/meta-data/$1"
}
AWS_REGION=$(imds placement/region) || die "EC2 메타데이터를 읽을 수 없습니다. EC2 인스턴스에서 실행하세요."
PUBLIC_IP=$(imds public-ipv4 || echo "<EC2 공인 IP>")
# .env에 적어 두어야 `docker compose up`을 직접 실행해도 리전이 빠지지 않는다.
for entry in "${VERSIONS[@]}"; do
  IFS='|' read -r version _ _ <<< "$entry"
  sed -i '/^AWS_REGION=/d' "$version/.env"
  echo "AWS_REGION=$AWS_REGION" >> "$version/.env"
done

# 4. 빌드 + 실행
for entry in "${VERSIONS[@]}"; do
  IFS='|' read -r version _ _ <<< "$entry"
  echo "$version 빌드 및 실행 중..."
  (cd "$version" && sudo docker compose up -d --build)
done

# 5. 확인: API 응답, 그리고 S3를 쓰면 컨테이너 안에서 버킷에 접근할 수 있는지
# 서명된 주소를 실제로 열어 본다 (브라우저가 이미지를 받을 때와 같은 방식).
S3_CHECK='from urllib.request import urlopen
from src.storage import s3, S3_BUCKET
if s3:
    s3.head_bucket(Bucket=S3_BUCKET)
    urlopen(s3.generate_presigned_url("list_objects_v2", Params={"Bucket": S3_BUCKET, "MaxKeys": 1}))
print("S3: " + S3_BUCKET if s3 else "로컬 볼륨")'
for entry in "${VERSIONS[@]}"; do
  IFS='|' read -r version api_port _ <<< "$entry"
  for _ in $(seq 60); do
    curl -sf -o /dev/null "http://localhost:$api_port/docs" && break
    sleep 1
  done
  curl -sf -o /dev/null "http://localhost:$api_port/docs" \
    || die "$version API가 응답하지 않습니다: cd $version && sudo docker compose logs api"
  services=(api)
  [ "$version" = "v2" ] && services+=(worker)
  for service in "${services[@]}"; do
    storage=$(cd "$version" && sudo docker compose exec -T "$service" python -c "$S3_CHECK" 2>&1 | tail -1) \
      || die "$version $service가 S3 버킷에 접근할 수 없습니다: $storage
  EC2의 IAM 역할 권한과 인스턴스 메타데이터 홉 제한(2)을 확인하세요. (backend/README.md)"
    echo "$version $service: 이미지 저장 위치 = $storage"
  done
done

cat <<EOF

배포 완료. Vercel 프로젝트의 환경 변수:
  BACKEND_V1_URL=http://$PUBLIC_IP:8000
  BACKEND_V2_URL=http://$PUBLIC_IP:8001
EOF
