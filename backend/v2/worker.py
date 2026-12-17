# Redis 큐에서 Job을 꺼내 실행하는 Worker 프로세스.
import logging
import signal

import redis

from src.executor import execute
from src.queue import dequeue

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s - %(message)s")
logger = logging.getLogger("worker")

running = True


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
