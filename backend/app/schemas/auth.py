"""Schemas cho luồng xác thực (đăng ký / đăng nhập / refresh / hồ sơ).

Lưu ý bảo mật:
- KHÔNG lộ `id` (số nguyên nội bộ) ra API — `UserResponse` định danh bằng email.
- Mật khẩu tối đa 72 byte: bcrypt chỉ dùng 72 byte đầu, giới hạn sớm để tránh
  hiểu nhầm (mật khẩu dài hơn bị cắt lặng lẽ).
"""

import datetime as dt

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    full_name: str | None = Field(default=None, max_length=255)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str


class UserResponse(BaseModel):
    # from_attributes: cho phép khởi tạo trực tiếp từ ORM object.
    model_config = ConfigDict(from_attributes=True)

    email: EmailStr
    full_name: str | None
    is_active: bool
    storage_quota_bytes: int
    created_at: dt.datetime
