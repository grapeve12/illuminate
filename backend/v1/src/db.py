# DB 연결, 세션, 테이블(Job)을 정의한다.
import os
from collections.abc import Generator
from datetime import datetime
from enum import Enum

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

load_dotenv()

engine = create_engine(
    f"postgresql+psycopg://{os.getenv('DB_USER')}:{os.getenv('DB_PASSWORD')}"
    f"@{os.getenv('DB_HOST')}:{os.getenv('DB_PORT')}/{os.getenv('DB_NAME')}"
)
SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session]:
    with SessionLocal() as db:
        yield db


class JobStatus(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[str]
    retry_count: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime | None] = mapped_column(default=datetime.now)
    started_at: Mapped[datetime | None]
    completed_at: Mapped[datetime | None]
    input_uri: Mapped[str | None]  # 원본
    enhanced_uri: Mapped[str | None]  # 중간 결과 (RetinexFormer)
    result_uri: Mapped[str | None]  # 최종 결과 (Real-ESRGAN)
    error: Mapped[str | None]
