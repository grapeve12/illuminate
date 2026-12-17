# Job 하나를 실행한다. API 프로세스의 BackgroundTasks가 호출한다.
import logging

from src.db import JobStatus, SessionLocal
from src.model_client import enhance, read_sample, upscale
from src.service import JobRepository, JobService
from src.storage import load, save

logger = logging.getLogger("worker")


def execute(job_id: int) -> None:
    with SessionLocal() as db:
        service = JobService(JobRepository(db))
        try:
            input_uri = service.update_status(job_id, JobStatus.RUNNING).input_uri
            logger.info(f"Job {job_id} 처리 시작")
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
            service.update_status(job_id, JobStatus.FAILED, error=str(e))
