"""Tiện ích bảo mật: băm mật khẩu (bcrypt) + phát/giải mã JWT.

Đây là lớp thuần hàm, không phụ thuộc DB — router auth (phase sau) sẽ dùng lại.
"""

import datetime as dt
from typing import Any, Literal

import bcrypt
from jose import jwt

from app.core.config import settings

TokenType = Literal["access", "refresh"]

# bcrypt chỉ xét 72 byte đầu của mật khẩu. Ta cắt tường minh để hành vi rõ ràng
# (mật khẩu tiếng Việt nhiều byte/ký tự có thể vượt 72 byte dù < 72 ký tự).
_BCRYPT_MAX_BYTES = 72


def _encode(password: str) -> bytes:
    return password.encode("utf-8")[:_BCRYPT_MAX_BYTES]


def hash_password(password: str) -> str:
    return bcrypt.hashpw(_encode(password), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(_encode(plain_password), hashed_password.encode("utf-8"))
    except ValueError:
        # Hash lưu bị hỏng/không đúng định dạng bcrypt.
        return False


def _create_token(subject: str, token_type: TokenType, expires_delta: dt.timedelta) -> str:
    now = dt.datetime.now(dt.UTC)
    payload: dict[str, Any] = {
        "sub": subject,
        "type": token_type,
        "iat": now,
        "exp": now + expires_delta,
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_access_token(subject: str) -> str:
    return _create_token(
        subject, "access", dt.timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )


def create_refresh_token(subject: str) -> str:
    return _create_token(
        subject, "refresh", dt.timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    )


def decode_token(token: str) -> dict[str, Any]:
    """Giải mã + xác thực chữ ký/hạn của token. Ném `JWTError` nếu không hợp lệ."""
    return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
