from datetime import datetime

from src.exceptions import NotFoundError
from src.models import Job, JobStatus
from src.repository import JobRepository


class JobService:
    def __init__(self, repo: JobRepository) -> None:
        self.repo = repo

    def create_job(self) -> Job:
        return self.repo.save(Job(status=JobStatus.PENDING))

    def get_job(self, job_id: int) -> Job:
        job = self.repo.get_by_id(job_id)
        if not job:
            raise NotFoundError("Job을 찾을 수 없습니다.")
        return job

    def update_status(self, job_id: int, status: JobStatus, error: str | None = None) -> Job:
        job = self.get_job(job_id)
        job.status = status
        job.error = error
        if status == JobStatus.RUNNING:
            job.started_at = datetime.now()
        elif status in (JobStatus.COMPLETED, JobStatus.FAILED):
            job.completed_at = datetime.now()
        return self.repo.save(job)
