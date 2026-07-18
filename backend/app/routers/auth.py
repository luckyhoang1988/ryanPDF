"""Router xác thực: đăng ký / đăng nhập / refresh / hồ sơ.

Được include với prefix `settings.API_V1_PREFIX` tại `main.py`, nên đường dẫn
thực tế là `/api/v1/auth/...`.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.security import OAuth2PasswordRequestForm
from jose import JWTError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import CurrentUser
from app.core.exceptions import UnauthorizedError
from app.core.security import create_access_token, create_refresh_token, decode_token
from app.db.session import get_db
from app.schemas.auth import (
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])

DbSession = Annotated[AsyncSession, Depends(get_db)]


def _issue_tokens(user_id: int) -> TokenResponse:
    subject = str(user_id)
    return TokenResponse(
        access_token=create_access_token(subject),
        refresh_token=create_refresh_token(subject),
    )


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Đăng ký tài khoản",
)
async def register(payload: RegisterRequest, db: DbSession) -> UserResponse:
    user = await auth_service.register_user(
        db, email=payload.email, password=payload.password, full_name=payload.full_name
    )
    return UserResponse.model_validate(user)


@router.post("/login", response_model=TokenResponse, summary="Đăng nhập (OAuth2 form)")
async def login(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: DbSession,
) -> TokenResponse:
    # OAuth2PasswordRequestForm: trường `username` mang email.
    user = await auth_service.authenticate(db, form_data.username, form_data.password)
    return _issue_tokens(user.id)


@router.post("/refresh", response_model=TokenResponse, summary="Làm mới token")
async def refresh(payload: RefreshRequest, db: DbSession) -> TokenResponse:
    try:
        claims = decode_token(payload.refresh_token)
    except JWTError as exc:
        raise UnauthorizedError("Refresh token không hợp lệ hoặc đã hết hạn.") from exc

    if claims.get("type") != "refresh":
        raise UnauthorizedError("Loại token không hợp lệ.")

    subject = claims.get("sub")
    try:
        user_id = int(subject) if subject is not None else None
    except (TypeError, ValueError):
        user_id = None
    if user_id is None:
        raise UnauthorizedError("Refresh token không hợp lệ.")

    # Đối chiếu user còn tồn tại & active trước khi cấp token mới.
    user = await auth_service.get_user_by_id(db, user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError("Người dùng không tồn tại hoặc đã bị vô hiệu hóa.")

    # Token rotation: cấp cả access + refresh mới.
    return _issue_tokens(user.id)


@router.get("/me", response_model=UserResponse, summary="Hồ sơ người dùng hiện tại")
async def me(current_user: CurrentUser) -> UserResponse:
    return UserResponse.model_validate(current_user)
