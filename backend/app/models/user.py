"""Model `users` — mục 6 của plan.

`id` là số nguyên nội bộ, KHÔNG lộ ra API (API dùng UUID cho tài nguyên file/job).
"""

import datetime as dt

from sqlalchemy import BigInteger, Boolean, DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

# Quota mặc định khi tạo user: 1 GiB.
DEFAULT_STORAGE_QUOTA_BYTES = 1_073_741_824


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    storage_quota_bytes: Mapped[int] = mapped_column(
        BigInteger, default=DEFAULT_STORAGE_QUOTA_BYTES, nullable=False
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    def __repr__(self) -> str:  # pragma: no cover - tiện debug
        return f"<User id={self.id} email={self.email!r}>"
