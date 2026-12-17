# Job 하나를 실행한다. API 프로세스의 BackgroundTasks가 호출한다.
import logging

from src.db import SessionLocal
from src.model_client import run_inference
from src.models import JobStatus
from src.repository import JobRepository
from src.service import JobService

logger = logging.getLogger(__name__)


def execute(job_id: int) -> None:
    with SessionLocal() as db:
        service = JobService(JobRepository(db))
        try:
            service.update_status(job_id, JobStatus.RUNNING)
            logger.info(f"Job {job_id} 처리 시작")
            run_inference()
            service.update_status(job_id, JobStatus.COMPLETED)
            logger.info(f"Job {job_id} 완료")
        except Exception as e:
            logger.error(f"Job {job_id} 실행 실패: {e}")
            service.update_status(job_id, JobStatus.FAILED, error=str(e))
