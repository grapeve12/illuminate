# Job의 규칙(JobService)과 DB 접근(JobRepository)을 정의한다.
from datetime import datetime

from sqlalchemy.orm import Session

from src.db import Job, JobStatus
from src.storage import save


class AppError(Exception):
    status_code = 500


class NotFoundError(AppError):
    status_code = 404


class JobRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, job_id: int) -> Job | None:
        return self.db.query(Job).filter(Job.id == job_id).first()

    def save(self, job: Job) -> Job:
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)
        return job


class JobService:
    def __init__(self, repo: JobRepository) -> None:
        self.repo = repo

    def create_job(self, image: bytes | None) -> Job:
        input_uri = save(image) if image is not None else None
        return self.repo.save(Job(status=JobStatus.PENDING, input_uri=input_uri))

    def get_job(self, job_id: int) -> Job:
        job = self.repo.get_by_id(job_id)
        if not job:
            raise NotFoundError("Job을 찾을 수 없습니다.")
        return job

    def set_enhanced_uri(self, job_id: int, uri: str) -> Job:
        job = self.get_job(job_id)
        job.enhanced_uri = uri
        return self.repo.save(job)

    def update_status(
        self,
        job_id: int,
        status: JobStatus,
        error: str | None = None,
        result_uri: str | None = None,
    ) -> Job:
        job = self.get_job(job_id)
        job.status = status
        job.error = error
        job.result_uri = result_uri
        if status == JobStatus.RUNNING:
            job.started_at = datetime.now()
        elif status in (JobStatus.COMPLETED, JobStatus.FAILED):
            job.completed_at = datetime.now()
        return self.repo.save(job)
