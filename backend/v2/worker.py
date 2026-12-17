# Redis 큐에서 Job을 꺼내 실행하는 Worker 프로세스.
import logging
import os
import signal

import redis

from src.db import JobStatus, SessionLocal
from src.model_client import enhance, read_sample, upscale
from src.queue import dequeue, enqueue
from src.service import JobRepository, JobService
from src.storage import load, save

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s - %(message)s")
logger = logging.getLogger("worker")

MAX_RETRIES = 3
# true면 재시도 없이 바로 FAILED 처리한다 (재시도가 없는 v1과 같은 조건으로 비교하기 위함).
BENCHMARK_MODE = os.getenv("BENCHMARK_MODE", "false").lower() == "true"

running = True


def execute(job_id: int) -> None:
    with SessionLocal() as db:
        service = JobService(JobRepository(db))
        input_uri = service.update_status(job_id, JobStatus.RUNNING).input_uri
        logger.info(f"Job {job_id} 처리 시작")
        try:
            image = load(input_uri) if input_uri else read_sample()
            enhanced = enhance(image)
            if input_uri:
                service.set_enhanced_uri(job_id, save(enhanced))
            result = upscale(enhanced)
            # 샘플로 실행한 벤치마크 Job은 결과를 저장하지 않는다.
            result_uri = save(result) if input_uri else None
            service.update_status(job_id, JobStatus.COMPLETED, result_uri=result_uri)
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


def stop(_signum: int, _frame: object) -> None:
    global running
    logger.info("종료 신호 수신. 현재 Job 처리 완료 후 종료합니다.")
    running = False


def run() -> None:
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    logger.info("Worker 시작. Redis 큐 대기 중...")

    while running:
        try:
            job_id = dequeue()
        except redis.exceptions.TimeoutError:
            logger.warning("Redis 응답 시간 초과. 다시 시도합니다.")
            continue
        if job_id is None:
            continue
        try:
            execute(job_id)
        except Exception:
            logger.exception(f"Job {job_id} 처리 중 예상치 못한 오류")


if __name__ == "__main__":
    run()
