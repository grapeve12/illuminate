# API 요청/응답 형식과 엔드포인트를 정의한다.
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from src.db import Job, get_db
from src.service import JobRepository, JobService
from worker import execute, job_pool

router = APIRouter(prefix="/jobs", tags=["jobs"])


class JobResponse(BaseModel):
    id: int
    status: str
    retry_count: int
    created_at: datetime | None
    started_at: datetime | None
    completed_at: datetime | None
    input_uri: str | None
    enhanced_uri: str | None
    result_uri: str | None

    model_config = {"from_attributes": True}


# scope="function": 응답 전에 세션을 닫아 DB 연결을 바로 반납한다.
def get_job_service(db: Session = Depends(get_db, scope="function")) -> JobService:
    return JobService(JobRepository(db))


@router.post("", response_model=JobResponse, status_code=201)
def create_job(
    image: UploadFile | None = None,
    service: JobService = Depends(get_job_service),
) -> Job:
    if image and not (image.content_type or "").startswith("image/"):
        raise HTTPException(400, "이미지 파일만 올릴 수 있습니다.")
    job = service.create_job(image.file.read() if image else None)
    job_pool.submit(execute, job.id)
    return job


@router.get("/{job_id}", response_model=JobResponse)
def get_job(job_id: int, service: JobService = Depends(get_job_service)) -> Job:
    return service.get_job(job_id)
