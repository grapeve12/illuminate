from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.orm import Session

from src.db import get_db
from src.executor import execute
from src.models import Job
from src.repository import JobRepository
from src.schemas import JobResponse
from src.service import JobService

router = APIRouter(prefix="/jobs", tags=["jobs"])


# scope="function": 응답 전에 세션을 닫아, BackgroundTask가 도는 동안 DB 연결을 붙잡지 않게 한다.
def get_job_service(db: Session = Depends(get_db, scope="function")) -> JobService:
    return JobService(JobRepository(db))


@router.post("", response_model=JobResponse, status_code=201)
def create_job(
    background_tasks: BackgroundTasks, service: JobService = Depends(get_job_service)
) -> Job:
    job = service.create_job()
    background_tasks.add_task(execute, job.id)
    return job


@router.get("/{job_id}", response_model=JobResponse)
def get_job(job_id: int, service: JobService = Depends(get_job_service)) -> Job:
    return service.get_job(job_id)
