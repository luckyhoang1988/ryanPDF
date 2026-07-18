"""Storage abstraction — mục 3 (checklist files/jobs).

`FileStorage` tách logic đọc/ghi file vật lý khỏi service/router phía trên, để
sau này thêm `S3FileStorage` (S3/MinIO) mà không phải sửa code gọi nó (plan
mục 6). MVP: `LocalFileStorage` ghi xuống đĩa cục bộ tại
`{STORAGE_ROOT}/{user_id}/{file_id}.{extension}`.
"""

from __future__ import annotations

import asyncio
import uuid
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Annotated

from fastapi import Depends

from app.core.config import settings


class FileStorage(ABC):
    """Giao diện lưu trữ file — service/router chỉ phụ thuộc vào interface này."""

    @abstractmethod
    async def save(
        self, *, user_id: int, file_id: uuid.UUID, extension: str, content: bytes
    ) -> str:
        """Ghi `content`, trả về `storage_path` để lưu vào cột `files.storage_path`."""

    @abstractmethod
    async def read(self, storage_path: str) -> bytes:
        """Đọc toàn bộ nội dung file tại `storage_path`."""

    @abstractmethod
    async def delete(self, storage_path: str) -> None:
        """Xóa file tại `storage_path`. Không lỗi nếu file đã không còn tồn tại."""

    @abstractmethod
    def url_for(self, storage_path: str) -> str | None:
        """URL truy cập trực tiếp (vd presigned URL của S3).

        `None` nghĩa là không có URL công khai — caller phải proxy nội dung qua
        API (đây là trường hợp của `LocalFileStorage`).
        """


class LocalFileStorage(FileStorage):
    """MVP: lưu file trên đĩa cục bộ, dưới `{root}/{user_id}/{file_id}.{ext}`.

    Thao tác đĩa chạy qua `asyncio.to_thread` để không block event loop, thay vì
    thêm dependency `aiofiles` — đủ dùng cho MVP (đĩa cục bộ, file PDF cỡ vừa).
    """

    def __init__(self, root: str | Path) -> None:
        self._root = Path(root)

    def _resolve(self, storage_path: str) -> Path:
        """Ghép `storage_path` (dạng "user_id/file_id.ext") với root.

        Chặn path traversal: sau khi resolve, kết quả phải nằm trong `root` —
        không tin tưởng mù quáng giá trị `storage_path` đọc từ DB.
        """
        root_resolved = self._root.resolve()
        target = (root_resolved / storage_path).resolve()
        if target != root_resolved and root_resolved not in target.parents:
            raise ValueError(f"storage_path không hợp lệ: {storage_path!r}")
        return target

    async def save(
        self, *, user_id: int, file_id: uuid.UUID, extension: str, content: bytes
    ) -> str:
        storage_path = f"{user_id}/{file_id}.{extension.lstrip('.')}"
        target = self._resolve(storage_path)

        def _write() -> None:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)

        await asyncio.to_thread(_write)
        return storage_path

    async def read(self, storage_path: str) -> bytes:
        target = self._resolve(storage_path)
        return await asyncio.to_thread(target.read_bytes)

    async def delete(self, storage_path: str) -> None:
        target = self._resolve(storage_path)
        await asyncio.to_thread(lambda: target.unlink(missing_ok=True))

    def url_for(self, storage_path: str) -> str | None:
        return None


# Singleton theo tiến trình (giống `engine`/`AsyncSessionLocal` ở db/session.py).
_local_storage = LocalFileStorage(settings.STORAGE_ROOT)


def get_file_storage() -> FileStorage:
    """FastAPI dependency: cấp instance `FileStorage` dùng chung."""
    return _local_storage


FileStorageDep = Annotated[FileStorage, Depends(get_file_storage)]
