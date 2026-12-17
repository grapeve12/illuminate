# Job의 규칙(JobService)과 DB 접근(JobRepository)을 정의한다.
from datetime import datetime

from sqlalchemy.orm import Session

from src.db import Job, JobStatus
from src.events import publish
from src.queue import enqueue
from src.storage import save

# 여기에 없는 상태(COMPLETED, FAILED, CANCELLED)는 종료 상태다.
ALLOWED_TRANSITIONS = {
    JobStatus.PENDING: {JobStatus.RUNNING, JobStatus.CANCELLED},
    # RUNNING -> PENDING은 실패한 Job을 재시도할 때 쓴다.
    JobStatus.RUNNING: {
        JobStatus.PENDING,
        JobStatus.COMPLETED,
        JobStatus.FAILED,
        JobStatus.CANCELLED,
    },
}


class AppError(Exception):
    status_code = 500


class NotFoundError(AppError):
    status_code = 404


class InvalidStateTransitionError(AppError):
    status_code = 409


class JobRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, job_id: int) -> Job | None:
        return self.db.query(Job).filter(Job.id == job_id).first()

    def get_all(self) -> list[Job]:
        return self.db.query(Job).all()

    def save(self, job: Job) -> Job:
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)
        return job

    def delete(self, job: Job) -> None:
        self.db.delete(job)
        self.db.commit()


class JobService:
    def __init__(self, repo: JobRepository) -> None:
        self.repo = repo

    def create_job(self, image: bytes | None) -> Job:
        input_uri = save(image) if image is not None else None
        job = self.repo.save(Job(status=JobStatus.PENDING, input_uri=input_uri))
        enqueue(job.id)
        return job

    def get_job(self, job_id: int) -> Job:
        job = self.repo.get_by_id(job_id)
        if not job:
            raise NotFoundError("Job을 찾을 수 없습니다.")
        return job

    def list_jobs(self) -> list[Job]:
        return self.repo.get_all()

    def set_enhanced_uri(self, job_id: int, uri: str) -> Job:
        job = self.get_job(job_id)
        job.enhanced_uri = uri
        return self.repo.save(job)

    def update_status(self, job_id: int, status: JobStatus, result_uri: str | None = None) -> Job:
        job = self.get_job(job_id)
        if status not in ALLOWED_TRANSITIONS.get(JobStatus(job.status), set()):
            raise InvalidStateTransitionError(
                f"'{job.status}' 상태에서 '{status.value}'로 전환할 수 없습니다."
            )
        job.status = status
        job.result_uri = result_uri
        if status == JobStatus.RUNNING:
            job.started_at = datetime.now()
        elif status in (JobStatus.COMPLETED, JobStatus.FAILED):
            job.completed_at = datetime.now()
        job = self.repo.save(job)
        publish(job_id, status)
        return job

    def increment_retry_count(self, job_id: int) -> Job:
        job = self.get_job(job_id)
        job.retry_count += 1
        return self.repo.save(job)

    def delete_job(self, job_id: int) -> None:
        self.repo.delete(self.get_job(job_id))
