# S3_BUCKET이 있으면 S3에, 없으면 로컬 폴더(IMAGE_DIR)에 이미지(전, 중간, 후)를 저장한다.
# DB에는 URI만 기록한다.
import os
import uuid
from pathlib import Path

import boto3
from botocore.config import Config

IMAGE_DIR = Path(os.getenv("IMAGE_DIR", "images"))
IMAGE_DIR.mkdir(parents=True, exist_ok=True)
S3_BUCKET = os.getenv("S3_BUCKET", "")
AWS_REGION = os.getenv("AWS_REGION", "")
PRESIGNED_URL_SECONDS = 600

if S3_BUCKET and not AWS_REGION:
    raise RuntimeError("S3_BUCKET을 쓰려면 AWS_REGION이 필요합니다.")

# 자격 증명은 EC2에 연결한 IAM 역할 사용, boto3가 자동으로 가져오기 때문에 KEY값을 입력할 필요가 없다.
# 서명된 주소는 버킷 리전의 주소와 SigV4로 만든다. 전역 주소나 SigV2로 만들면
# 최근 리전(eu-central-1 등)에서 리다이렉트되거나 거부된다.
s3 = (
    boto3.client(
        "s3",
        region_name=AWS_REGION,
        config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}),
    )
    if S3_BUCKET
    else None
)


def _key(uri: str) -> str:
    return f"images/{Path(uri).name}"


def save(image: bytes) -> str:
    uri = f"/images/{uuid.uuid4().hex}.png"
    if s3:
        s3.put_object(Bucket=S3_BUCKET, Key=_key(uri), Body=image, ContentType="image/png")
    else:
        (IMAGE_DIR / Path(uri).name).write_bytes(image)
    return uri


def load(uri: str) -> bytes:
    if s3:
        return s3.get_object(Bucket=S3_BUCKET, Key=_key(uri))["Body"].read()
    return (IMAGE_DIR / Path(uri).name).read_bytes()


def presigned_url(uri: str) -> str:
    """S3 객체를 잠시 동안 직접 받을 수 있는 서명된 주소."""
    return s3.generate_presigned_url(
        "get_object",
        Params={"Bucket": S3_BUCKET, "Key": _key(uri)},
        ExpiresIn=PRESIGNED_URL_SECONDS,
    )
