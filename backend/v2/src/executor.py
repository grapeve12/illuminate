# Job 하나를 실행한다. 별도 프로세스인 Worker가 호출한다.
import logging
import os

from src.db import SessionLocal
from src.model_client import run_inference
from src.models import JobStatus
from src.queue import enqueue
from src.repository import JobRepository
from src.service import JobService

logger = logging.getLogger(__name__)

MAX_RETRIES = 3
# true면 재시도 없이 바로 FAILED 처리한다 (재시도가 없는 v1과 같은 조건으로 비교하기 위함).
BENCHMARK_MODE = os.getenv("BENCHMARK_MODE", "false").lower() == "true"


def execute(job_id: int) -> None:
    with SessionLocal() as db:
        service = JobService(JobRepository(db))
        service.update_status(job_id, JobStatus.RUNNING)
        logger.info(f"Job {job_id} 처리 시작")
        try:
            run_inference()
            service.update_status(job_id, JobStatus.COMPLETED)
            logger.info(f"Job {job_id} 완료")
        except Exception as e:
            logger.error(f"Job {job_id} 실행 실패: {e}")
            if (
                not BENCHMARK_MODE
                and service.increment_retry_count(job_id).retry_count <= MAX_RETRIES
            ):
                service.update_status(job_id, JobStatus.PENDING)
                enqueue(job_id)
            else:
                service.update_status(job_id, JobStatus.FAILED)
