"""Schemas cho files — mục 4 (checklist files/jobs).

Lưu ý bảo mật (theo mẫu `schemas/auth.py`):
- KHÔNG lộ `storage_path`/`thumbnail_path` (đường dẫn đĩa nội bộ) ra API — chỉ lộ
  `has_thumbnail`; client lấy ảnh qua endpoint proxy riêng (giống download), không
  bao giờ trỏ thẳng vào đường dẫn đĩa.
- `id` là UUID nên an toàn để lộ ra API (khác `users.id`, xem `models/file.py`).
"""

import datetime as dt
import uuid

from pydantic import BaseModel, ConfigDict, Field, computed_field

from app.models.file import FileSource


class FileResponse(BaseModel):
    # from_attributes: cho phép khởi tạo trực tiếp từ ORM object `File`.
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    original_filename: str
    mime_type: str
    size_bytes: int
    page_count: int | None
    source: FileSource
    is_permanent: bool
    created_at: dt.datetime

    # Đọc từ `File.thumbnail_path` nhưng không lộ ra response (exclude=True) —
    # chỉ dùng để tính `has_thumbnail`.
    thumbnail_path: str | None = Field(default=None, exclude=True, repr=False)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def has_thumbnail(self) -> bool:
        return self.thumbnail_path is not None
