# Redis List를 사용한 Job 큐. RPUSH로 추가하고 BLPOP으로 꺼낸다 (FIFO).
import os

import redis
from dotenv import load_dotenv

load_dotenv()

QUEUE_KEY = "job_queue"
DEQUEUE_TIMEOUT_SECONDS = 5

redis_client = redis.Redis(
    host=os.getenv("REDIS_HOST", "localhost"),
    port=int(os.getenv("REDIS_PORT", "6379")),
    decode_responses=True,
    # BLPOP 대기 시간보다 커야 정상 대기를 연결 장애로 오인하지 않는다.
    socket_timeout=DEQUEUE_TIMEOUT_SECONDS + 2,
    socket_connect_timeout=3,
)


def enqueue(job_id: int) -> None:
    redis_client.rpush(QUEUE_KEY, job_id)


def dequeue() -> int | None:
    """Job ID를 꺼낸다. DEQUEUE_TIMEOUT_SECONDS 동안 없으면 None을 반환한다."""
    item = redis_client.blpop(QUEUE_KEY, timeout=DEQUEUE_TIMEOUT_SECONDS)
    return int(item[1]) if item else None
