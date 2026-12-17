# Redis Pub/Sub으로 Job 상태 변경 이벤트를 발행하고 구독한다.
import asyncio
import json
import os
from collections.abc import AsyncGenerator, Callable

import redis.asyncio as aioredis

from src.models import JobStatus
from src.queue import redis_client


def _event(job_id: int, status: str) -> str:
    return json.dumps({"job_id": job_id, "status": status})


def publish(job_id: int, status: JobStatus) -> None:
    redis_client.publish(f"job:{job_id}", _event(job_id, status.value))


async def subscribe(
    job_id: int, get_status: Callable[[int], str]
) -> AsyncGenerator[dict[str, str]]:
    """현재 상태를 먼저 보내고, 이후의 상태 변경을 SSE 이벤트로 보낸다.

    Pub/Sub은 구독 이전 메시지를 재생하지 않으므로, 현재 상태는 반드시 구독한 뒤에 읽어야
    그 사이의 변경을 놓치지 않는다. 하트비트와 연결 해제 감지는 EventSourceResponse가 처리한다.
    """
    client = aioredis.Redis(
        host=os.getenv("REDIS_HOST", "localhost"),
        port=int(os.getenv("REDIS_PORT", "6379")),
        decode_responses=True,
        socket_timeout=None,
    )
    async with client, client.pubsub(ignore_subscribe_messages=True) as pubsub:
        await pubsub.subscribe(f"job:{job_id}")
        yield {"data": _event(job_id, await asyncio.to_thread(get_status, job_id))}
        async for message in pubsub.listen():
            yield {"data": message["data"]}
