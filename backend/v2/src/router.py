# API 요청/응답 형식과 엔드포인트를 정의한다.
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from src.db import Job, JobStatus, SessionLocal, get_db
from src.events import subscribe
from src.service import JobRepository, JobService

router = APIRouter(prefix="/jobs", tags=["jobs"])


class JobUpdate(BaseModel):
    status: JobStatus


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


# scope="function": 응답 전에 세션을 닫아, SSE 스트림이 열려 있는 동안 DB 연결을 붙잡지 않게 한다.
def get_job_service(db: Session = Depends(get_db, scope="function")) -> JobService:
    return JobService(JobRepository(db))


@router.post("", response_model=JobResponse, status_code=201)
def create_job(
    image: UploadFile | None = None, service: JobService = Depends(get_job_service)
) -> Job:
    if image and not (image.content_type or "").startswith("image/"):
        raise HTTPException(400, "이미지 파일만 올릴 수 있습니다.")
    return service.create_job(image.file.read() if image else None)


@router.get("/{job_id}", response_model=JobResponse)
def get_job(job_id: int, service: JobService = Depends(get_job_service)) -> Job:
    return service.get_job(job_id)


@router.get("", response_model=list[JobResponse])
def list_jobs(service: JobService = Depends(get_job_service)) -> list[Job]:
    return service.list_jobs()


@router.put("/{job_id}", response_model=JobResponse)
def update_job(job_id: int, job: JobUpdate, service: JobService = Depends(get_job_service)) -> Job:
    return service.update_status(job_id, job.status)


@router.delete("/{job_id}", status_code=204)
def delete_job(job_id: int, service: JobService = Depends(get_job_service)) -> None:
    service.delete_job(job_id)


def _get_status(job_id: int) -> str:
    with SessionLocal() as db:
        return JobService(JobRepository(db)).get_job(job_id).status


@router.get("/{job_id}/events")
def stream_job_events(
    job_id: int, service: JobService = Depends(get_job_service)
) -> EventSourceResponse:
    service.get_job(job_id)  # 없는 Job이면 스트림을 열기 전에 404를 반환한다.
    # no-transform: 중간 프록시(Next.js rewrites 등)가 압축하느라 이벤트를 모아 두지 않게 한다.
    return EventSourceResponse(
        subscribe(job_id, _get_status), headers={"Cache-Control": "no-store, no-transform"}
    )
