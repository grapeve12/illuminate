# Backend 배포 (EC2 + S3)

EC2 한 대에서 v1(포트 8000)과 v2(포트 8001)를 함께 실행하고, 이미지는 S3에 저장한다.
프론트엔드(Vercel)는 `/api/v1`, `/api/v2` 요청을 EC2로 전달하고, 이미지는 S3에서 직접 받는다.

## 1. AWS 콘솔에서 한 번만 할 일

### S3 버킷
- 퍼블릭 액세스 차단은 켜 둔다 (이미지는 서명된 주소로만 열린다).
- 권한 → CORS: 화면에서 결과 이미지를 읽어 얼굴을 잘라내려면 필요하다.

```json
[{ "AllowedOrigins": ["*"], "AllowedMethods": ["GET"], "AllowedHeaders": ["*"] }]
```

### IAM 역할 (EC2용)
신뢰할 수 있는 엔터티는 EC2, 권한은 아래 인라인 정책 하나. `<버킷>`을 바꾼다.

```json
{
  "Version": "2012-10-17",
  "Statement": [
    { "Effect": "Allow", "Action": ["s3:GetObject", "s3:PutObject"], "Resource": "arn:aws:s3:::<버킷>/images/*" },
    { "Effect": "Allow", "Action": "s3:ListBucket", "Resource": "arn:aws:s3:::<버킷>" }
  ]
}
```

### EC2 인스턴스
| 항목 | 값 |
|---|---|
| AMI | Ubuntu 24.04 |
| 유형 / 디스크 | t3.small 이상 / 20GB |
| 보안 그룹 | 22(내 IP), 8000·8001(0.0.0.0/0, Vercel이 접속한다) |
| IAM 인스턴스 프로파일 | 위에서 만든 역할 |
| 고급 → 메타데이터 응답 홉 제한 | **2** (1이면 컨테이너 안에서 IAM 역할을 쓸 수 없다) |

인스턴스를 껐다 켜도 주소가 바뀌지 않게 탄력적 IP를 연결해 두면 Vercel 설정을 다시 할 필요가 없다.

## 2. EC2에서 실행

```bash
git clone https://github.com/grapeve12/illuminate.git
cd illuminate/backend
bash deploy.sh      # 처음: Docker 설치 + v1/.env, v2/.env 생성 후 멈춤
nano v1/.env        # RETINEX_URL, REALESRGAN_URL, S3_BUCKET 채우기 (v2/.env도)
bash deploy.sh      # 빌드 + 실행 + 확인, 마지막에 Vercel 환경 변수를 출력한다
```

- 업데이트: `git pull && bash deploy.sh`
- 중지: `bash deploy.sh stop` (DB와 이미지는 남는다)
- 로그: `cd v2 && sudo docker compose logs -f api worker`

## 3. Vercel 환경 변수

| 변수 | 값 |
|---|---|
| `BACKEND_V1_URL` | `http://<EC2 IP>:8000` |
| `BACKEND_V2_URL` | `http://<EC2 IP>:8001` |
| `NEXT_PUBLIC_API_URL_V1` | `/api/v1` 또는 `/api/v2` |
| `FACE_URL` | `ml/start.sh`가 출력한 주소 |

값을 바꾸면 다시 배포해야 적용된다 (빌드할 때 읽는다).
