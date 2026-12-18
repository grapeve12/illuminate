# Job 하나를 실행한다. API 프로세스 안의 전용 스레드(job_pool)에서 돈다.
import logging
from concurrent.futures import ThreadPoolExecutor

from src.db import JobStatus, SessionLocal
from src.model_client import enhance, read_sample, upscale
from src.service import JobRepository, JobService
from src.storage import load, save

logger = logging.getLogger("worker")

# API와 스레드를 나눠 쓰지 않도록 분리하고, 동시에 실행할 Job 수를 제한한다.
# 나머지 Job은 메모리에서 기다리므로 API가 재시작되면 사라진다.
job_pool = ThreadPoolExecutor(max_workers=3)


def execute(job_id: int) -> None:
    with SessionLocal() as db:
        service = JobService(JobRepository(db))
        try:
            input_uri = service.update_status(job_id, JobStatus.RUNNING).input_uri
            db.close()  # 모델을 기다리는 동안 커넥션을 반납한다. 다음 쿼리에서 다시 얻는다.
            logger.info(f"Job {job_id} 처리 시작")
            image = load(input_uri) if input_uri else read_sample()
            enhanced = enhance(image)
            if input_uri:
                service.set_enhanced_uri(job_id, save(enhanced))
                db.close()
            result = upscale(enhanced)
            result_uri = save(result) if input_uri else None
            service.update_status(job_id, JobStatus.COMPLETED, result_uri=result_uri)
            logger.info(f"Job {job_id} 완료")
        except Exception as e:
            logger.error(f"Job {job_id} 실행 실패: {e}")
            service.update_status(job_id, JobStatus.FAILED, error=str(e))
