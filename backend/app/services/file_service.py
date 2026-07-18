"""Logic nghiệp vụ files — mục 5 (checklist files/jobs).

Router chỉ chuyển đổi request/response; validate upload, quota, ownership nằm
ở đây, theo đúng mẫu tách lớp của `auth_service.py`.
"""

import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    FileTooLargeError,
    NotFoundError,
    QuotaExceededError,
    UnsupportedMediaError,
)
from app.models.file import File, FileSource
from app.models.user import User
from app.services.storage import FileStorage

# Plan mục 4: size limit 50MB/file.
MAX_UPLOAD_SIZE_BYTES = 50 * 1024 * 1024

# Phase 1 (mục 11) chỉ có tool PDF (merge/rotate/delete/split) -> upload hiện
# chỉ nhận PDF. Ảnh/docx sẽ thêm validation riêng khi làm Image->PDF/Word->PDF,
# không đoán trước định dạng chưa cần dùng.
ALLOWED_UPLOAD_MIME_TYPE = "application/pdf"
_PDF_MAGIC = b"%PDF-"


def _validate_upload(content: bytes) -> None:
    """Check size + magic bytes thực tế (không tin Content-Type client tự khai)."""
    if len(content) > MAX_UPLOAD_SIZE_BYTES:
        raise FileTooLargeError(detail={"max_bytes": MAX_UPLOAD_SIZE_BYTES})
    if not content.startswith(_PDF_MAGIC):
        raise UnsupportedMediaError(detail={"allowed": [ALLOWED_UPLOAD_MIME_TYPE]})


async def save_upload(
    db: AsyncSession,
    storage: FileStorage,
    *,
    user_id: int,
    original_filename: str,
    content: bytes,
) -> File:
    """Validate rồi ghi file mới lên storage + tạo bản ghi `files` (tạm thời).

    File tạo ra luôn `is_permanent=False` — client phải gọi riêng
    `save_permanent` (có quota check) để giữ lại lâu dài.
    """
    _validate_upload(content)

    file_id = uuid.uuid4()
    storage_path = await storage.save(
        user_id=user_id, file_id=file_id, extension="pdf", content=content
    )

    file = File(
        id=file_id,
        user_id=user_id,
        original_filename=original_filename,
        storage_path=storage_path,
        mime_type=ALLOWED_UPLOAD_MIME_TYPE,
        size_bytes=len(content),
        source=FileSource.UPLOAD,
        is_permanent=False,
    )
    db.add(file)
    await db.commit()
    await db.refresh(file)
    return file


async def get_owned_file(db: AsyncSession, *, file_id: uuid.UUID, user_id: int) -> File:
    """Lấy file theo id, chỉ trả về nếu thuộc `user_id` và chưa bị xóa mềm.

    Ném `NotFoundError` (không phải `ForbiddenError`) cả khi file không tồn tại
    lẫn khi file thuộc user khác — hai trường hợp phải giống hệt nhau (response,
    status code) để không lộ cho kẻ tấn công biết file id đó có tồn tại hay
    không (chống IDOR/enumeration), cùng nguyên tắc với `authenticate` ở
    `auth_service.py`.
    """
    file = await db.scalar(
        select(File).where(
            File.id == file_id, File.user_id == user_id, File.deleted_at.is_(None)
        )
    )
    if file is None:
        raise NotFoundError("Không tìm thấy file.")
    return file


async def list_files(db: AsyncSession, user_id: int) -> Sequence[File]:
    """Danh sách file (chưa xóa mềm) của user, mới nhất trước."""
    result = await db.scalars(
        select(File)
        .where(File.user_id == user_id, File.deleted_at.is_(None))
        .order_by(File.created_at.desc())
    )
    return result.all()


async def get_permanent_usage_bytes(db: AsyncSession, user_id: int) -> int:
    """Tổng `size_bytes` các file `is_permanent=True` (chưa xóa mềm) của user."""
    total = await db.scalar(
        select(func.coalesce(func.sum(File.size_bytes), 0)).where(
            File.user_id == user_id, File.is_permanent.is_(True), File.deleted_at.is_(None)
        )
    )
    return int(total)


async def save_permanent(db: AsyncSession, *, file: File, user: User) -> File:
    """Đánh dấu file là permanent, sau khi kiểm tra quota tổng (plan mục 5.3).

    Ném `QuotaExceededError` nếu (dung lượng permanent hiện tại + file này) vượt
    `user.storage_quota_bytes`. Idempotent: file đã permanent thì trả về luôn,
    không tính lại quota.
    """
    if file.is_permanent:
        return file

    current_usage = await get_permanent_usage_bytes(db, user.id)
    if current_usage + file.size_bytes > user.storage_quota_bytes:
        raise QuotaExceededError(
            detail={
                "quota_bytes": user.storage_quota_bytes,
                "used_bytes": current_usage,
                "file_bytes": file.size_bytes,
            }
        )

    file.is_permanent = True
    await db.commit()
    await db.refresh(file)
    return file


async def soft_delete(db: AsyncSession, *, file: File) -> None:
    """Đánh dấu `deleted_at` (xóa mềm) — không xóa vật lý trên storage.

    Hard delete file tạm chạy qua cron 24h riêng (plan mục 5.2), không phải ở
    đây; DELETE của user chỉ ẩn file khỏi danh sách/quota ngay lập tức.
    """
    file.deleted_at = func.now()
    await db.commit()
