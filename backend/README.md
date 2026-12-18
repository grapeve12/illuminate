# Server

저조도 이미지 복원 웹 서비스의 백엔드 서버입니다.
Runpod에 베포한 모델 엔드포인트를 호출하여 **RetinexFormer(저조도 개선) → Real-ESRGAN(업스케일)** 순으로 복원한 뒤 URI 형태로 클라이언트에 이미지를 제공합니다.

총 두 가지 버전의 백엔드로 이루어져 있습니다.
1. `v1`: [이전 버전](https://github.com/F-R-I-D-AI/backend)
2. `v2`: 비동기 큐 + SSE를 도입하였습니다.

## 배포 환경 (AWS EC2 + S3)

| 항목 | 값 |
|---|---|
| AMI | Ubuntu 24.04 |
| 유형 / 디스크 | t3.small 이상 / 20GB |
| 보안 그룹 | 22(내 IP), 8000·8001(0.0.0.0/0, Vercel이 접속한다) |
| IAM 인스턴스 프로파일 | 위에서 만든 역할 |
| 고급 → 메타데이터 응답 홉 제한 | **2** (1이면 컨테이너 안에서 IAM 역할을 쓸 수 없다) |

### S3 버킷
- 퍼블릭 액세스 차단은 켜 둔다 (이미지는 서명된 주소로만 열린다).
- 권한 → CORS: 화면에서 결과 이미지를 읽어 얼굴을 잘라내려면 필요하다.

```json
[{ "AllowedOrigins": ["*"], "AllowedMethods": ["GET"], "AllowedHeaders": ["*"] }]
```

```json
{
  "Version": "2012-10-17",
  "Statement": [
    { "Effect": "Allow", "Action": ["s3:GetObject", "s3:PutObject"], "Resource": "arn:aws:s3:::<버킷>/images/*" },
    { "Effect": "Allow", "Action": "s3:ListBucket", "Resource": "arn:aws:s3:::<버킷>" }
  ]
}
```

![Next.js](https://img.shields.io/badge/Next.js-000000?style=for-the-badge\&logo=next.js\&logoColor=white)

## 주요 엔드포인트

개발자용 환경 변수 설정:

```
NEXT_PUBLIC_API_URL_V1=/api/v1   # v2 백엔드를 쓰려면 /api/v2
FACE_URL=http://localhost:3000/api/mock/detect_faces   # 실제 탐지: ml/start.sh가 출력한 FACE_URL
```


## 보안

## 실행

```bash
git clone https://github.com/grapeve12/illuminate.git
cd illuminate/backend
bash deploy.sh      # 처음: Docker 설치 + v1/.env, v2/.env 생성 후 멈춤
nano v1/.env        # RETINEX_URL, REALESRGAN_URL, S3_BUCKET 채우기 (v2/.env도)
bash deploy.sh      # 빌드 + 실행 + 확인, 마지막에 Vercel 환경 변수를 출력한다
```

- 업데이트: `git pull && bash deploy.sh`
- 중지: `bash deploy.sh stop`
- 로그: `cd v2 && sudo docker compose logs -f api worker`

## License

MIT License — 자유롭게 사용 및 확장 가능합니다.