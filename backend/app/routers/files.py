"""Router files: upload / list / get / download / save-permanent / delete.

Được include với prefix `settings.API_V1_PREFIX` tại `main.py`, nên đường dẫn
thực tế là `/api/v1/files/...`. Router chỉ chuyển đổi request/response; toàn bộ
validate/quota/ownership nằm ở `file_service.py`.
"""

import re
import uuid
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, UploadFile, status
from fastapi import File as UploadFileParam
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import CurrentUser
from app.db.session import get_db
from app.schemas.file import FileResponse
from app.services import file_service
from app.services.storage import FileStorageDep

router = APIRouter(prefix="/files", tags=["files"])

DbSession = Annotated[AsyncSession, Depends(get_db)]


def _content_disposition(filename: str) -> str:
    """Dựng header Content-Disposition an toàn từ `original_filename` do client đặt.

    `original_filename` không đáng tin (client tự khai) — loại bỏ CR/LF/dấu ngoặc
    kép để chặn header injection, và thêm `filename*` (RFC 5987) để giữ đúng tên
    file có ký tự Unicode (vd tiếng Việt) thay vì chỉ dựa vào bản ASCII lược bỏ.
    """
    safe = re.sub(r'[\r\n"]', "", filename)
    encoded = quote(safe, safe="")
    return f'attachment; filename="{safe}"; filename*=UTF-8\'\'{encoded}'


@router.post(
    "",
    response_model=FileResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload file (PDF)",
)
async def upload(
    current_user: CurrentUser,
    db: DbSession,
    storage: FileStorageDep,
    upload_file: Annotated[UploadFile, UploadFileParam(...)],
) -> FileResponse:
    content = await upload_file.read()
    file = await file_service.save_upload(
        db,
        storage,
        user_id=current_user.id,
        original_filename=upload_file.filename or "file.pdf",
        content=content,
    )
    return FileResponse.model_validate(file)


@router.get("", response_model=list[FileResponse], summary="Danh sách file của tôi")
async def list_files(current_user: CurrentUser, db: DbSession) -> list[FileResponse]:
    files = await file_service.list_files(db, current_user.id)
    return [FileResponse.model_validate(f) for f in files]


@router.get("/{file_id}", response_model=FileResponse, summary="Chi tiết file")
async def get_file(file_id: uuid.UUID, current_user: CurrentUser, db: DbSession) -> FileResponse:
    file = await file_service.get_owned_file(db, file_id=file_id, user_id=current_user.id)
    return FileResponse.model_validate(file)


@router.get("/{file_id}/download", summary="Tải nội dung file")
async def download_file(
    file_id: uuid.UUID,
    current_user: CurrentUser,
    db: DbSession,
    storage: FileStorageDep,
) -> Response:
    file = await file_service.get_owned_file(db, file_id=file_id, user_id=current_user.id)
    content = await storage.read(file.storage_path)
    return Response(
        content=content,
        media_type=file.mime_type,
        headers={"Content-Disposition": _content_disposition(file.original_filename)},
    )


@router.post(
    "/{file_id}/save-permanent",
    response_model=FileResponse,
    summary="Lưu vào Tệp của tôi (kiểm tra quota)",
)
async def save_permanent(
    file_id: uuid.UUID, current_user: CurrentUser, db: DbSession
) -> FileResponse:
    file = await file_service.get_owned_file(db, file_id=file_id, user_id=current_user.id)
    file = await file_service.save_permanent(db, file=file, user=current_user)
    return FileResponse.model_validate(file)


@router.delete(
    "/{file_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Xóa file (xóa mềm)",
)
async def delete_file(file_id: uuid.UUID, current_user: CurrentUser, db: DbSession) -> None:
    file = await file_service.get_owned_file(db, file_id=file_id, user_id=current_user.id)
    await file_service.soft_delete(db, file=file)
