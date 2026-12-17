from datetime import datetime

from pydantic import BaseModel

from src.models import JobStatus


class JobUpdate(BaseModel):
    status: JobStatus


class JobResponse(BaseModel):
    id: int
    status: str
    retry_count: int
    created_at: datetime | None
    started_at: datetime | None
    completed_at: datetime | None

    model_config = {"from_attributes": True}
