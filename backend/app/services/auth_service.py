"""Logic nghiệp vụ xác thực — tách khỏi tầng HTTP (router).

Router chỉ chuyển đổi request/response; mọi quy tắc (trùng email, xác thực mật
khẩu, chống lộ thông tin qua timing) nằm ở đây.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import EmailAlreadyExistsError, UnauthorizedError
from app.core.security import hash_password, verify_password
from app.models.user import User

# Hash "mồi" để verify khi email không tồn tại → thời gian phản hồi tương đương
# trường hợp có user, giảm rò rỉ (user enumeration) qua timing.
_DUMMY_HASH = hash_password("dummy-password-for-constant-time-check")


def _normalize_email(email: str) -> str:
    return email.strip().lower()


async def get_user_by_email(db: AsyncSession, email: str) -> User | None:
    return await db.scalar(select(User).where(User.email == _normalize_email(email)))


async def get_user_by_id(db: AsyncSession, user_id: int) -> User | None:
    return await db.scalar(select(User).where(User.id == user_id))


async def register_user(
    db: AsyncSession, email: str, password: str, full_name: str | None
) -> User:
    """Tạo user mới. Ném `EmailAlreadyExistsError` (409) nếu email đã tồn tại."""
    email = _normalize_email(email)
    if await get_user_by_email(db, email) is not None:
        raise EmailAlreadyExistsError(detail={"field": "email"})

    user = User(
        email=email,
        hashed_password=hash_password(password),
        full_name=full_name,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def authenticate(db: AsyncSession, email: str, password: str) -> User:
    """Xác thực đăng nhập. Ném `UnauthorizedError` với thông báo chung (không tiết
    lộ email tồn tại hay không)."""
    user = await get_user_by_email(db, email)

    # Luôn chạy verify (kể cả khi user None) để giữ thời gian ổn định.
    hashed = user.hashed_password if user is not None else _DUMMY_HASH
    password_ok = verify_password(password, hashed)

    if user is None or not password_ok:
        raise UnauthorizedError("Email hoặc mật khẩu không đúng.")
    if not user.is_active:
        raise UnauthorizedError("Tài khoản đã bị vô hiệu hóa.")
    return user
