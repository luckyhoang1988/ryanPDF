"""Model `jobs` — mục 6 của plan.

Xử lý bất đồng bộ: client tạo job (`POST /api/jobs`, phase sau) nhận ngay
`job_id` với status=pending, rồi poll `GET /api/jobs/{id}`. Bảng này (và 2 bảng
liên kết `job_input_files` / `job_output_files`) chỉ định nghĩa schema ở tăng
này — dispatcher/tool logic sẽ thêm ở tăng kế tiếp.
"""

import datetime as dt
import enum
import uuid

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Uuid

from app.db.base import Base


class JobTool(str, enum.Enum):
    MERGE = "merge"
    SPLIT = "split"
    COMPRESS = "compress"
    ROTATE = "rotate"
    DELETE_PAGES = "delete_pages"
    PDF_TO_IMAGE = "pdf_to_image"
    IMAGE_TO_PDF = "image_to_pdf"
    WORD_TO_PDF = "word_to_pdf"


class JobStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), index=True, nullable=False
    )
    tool: Mapped[JobTool] = mapped_column(Enum(JobTool), nullable=False)
    status: Mapped[JobStatus] = mapped_column(
        Enum(JobStatus), default=JobStatus.PENDING, nullable=False
    )
    params: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    error_message: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    started_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    finished_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    def __repr__(self) -> str:  # pragma: no cover - tiện debug
        return f"<Job id={self.id} tool={self.tool} status={self.status}>"


class JobInputFile(Base):
    """Bảng liên kết `job_input_files` — thứ tự file đầu vào của 1 job (vd Merge)."""

    __tablename__ = "job_input_files"

    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("jobs.id"), primary_key=True
    )
    file_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("files.id"), primary_key=True
    )
    order_index: Mapped[int] = mapped_column(Integer, nullable=False)


class JobOutputFile(Base):
    """Bảng liên kết `job_output_files` — file kết quả sinh ra bởi 1 job."""

    __tablename__ = "job_output_files"

    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("jobs.id"), primary_key=True
    )
    file_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("files.id"), primary_key=True
    )
