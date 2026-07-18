"""Engine & session async cho SQLAlchemy.

`create_async_engine` khởi tạo lazy — không mở kết nối tới Postgres cho đến khi
có truy vấn thực sự. Nhờ vậy app (và endpoint `/health`) khởi động được kể cả
khi DB chưa sẵn sàng.
"""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import settings

engine = create_async_engine(
    settings.database_url,
    echo=settings.DEBUG,
    pool_pre_ping=True,
    future=True,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency: cấp một AsyncSession theo vòng đời request.

    Session tự rollback + close khi thoát context nếu không được commit.
    Service/router chịu trách nhiệm commit khi ghi dữ liệu.
    """
    async with AsyncSessionLocal() as session:
        yield session
