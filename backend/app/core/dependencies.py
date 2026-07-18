"""Dependency dùng chung cho router.

`get_current_user` sẵn sàng cho router auth/files/jobs (phase sau). Hiện chưa có
endpoint nào sử dụng, nhưng đây là điểm gác cổng chống IDOR — mọi tài nguyên đều
đối chiếu `current_user.id`.
"""

from typing import Annotated

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import UnauthorizedError
from app.core.security import decode_token
from app.db.session import get_db
from app.models.user import User

# auto_error=False để tự kiểm soát lỗi và trả đúng error contract.
oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl=f"{settings.API_V1_PREFIX}/auth/login", auto_error=False
)


async def get_current_user(
    token: Annotated[str | None, Depends(oauth2_scheme)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    if not token:
        raise UnauthorizedError("Thiếu access token.")
    try:
        payload = decode_token(token)
    except JWTError as exc:
        raise UnauthorizedError("Token không hợp lệ hoặc đã hết hạn.") from exc

    if payload.get("type") != "access":
        raise UnauthorizedError("Loại token không hợp lệ.")

    subject = payload.get("sub")
    if subject is None:
        raise UnauthorizedError("Token thiếu subject.")
    try:
        user_id = int(subject)
    except (TypeError, ValueError) as exc:
        raise UnauthorizedError("Subject của token không hợp lệ.") from exc

    user = await db.scalar(select(User).where(User.id == user_id))
    if user is None or not user.is_active:
        raise UnauthorizedError("Người dùng không tồn tại hoặc đã bị vô hiệu hóa.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
