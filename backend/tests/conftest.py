"""Fixtures pytest dùng chung.

DB test: SQLite in-memory (aiosqlite) — chạy được không cần Postgres, mỗi test
một DB sạch. Bảng tạo từ `Base.metadata` (không qua Alembic) cho nhanh & tách biệt.
Lưu ý: production/migration vẫn dùng PostgreSQL; SQLite chỉ phục vụ test.

Storage test: `LocalFileStorage` trỏ về thư mục tạm (tmp_path) — mỗi test có
vùng lưu trữ riêng, tự dọn dẹp sau khi chạy, không ảnh hưởng storage thật.
"""

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401 — nạp model để Base.metadata đầy đủ
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.services.storage import LocalFileStorage, get_file_storage


@pytest.fixture
async def db_sessionmaker() -> async_sessionmaker[AsyncSession]:
    """Engine SQLite in-memory + tạo bảng. StaticPool để giữ 1 kết nối (in-memory
    sẽ mất dữ liệu nếu mở nhiều kết nối)."""
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    maker = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
    )
    yield maker
    await engine.dispose()


@pytest.fixture
async def client(
    db_sessionmaker: async_sessionmaker[AsyncSession], tmp_path: object
) -> AsyncClient:
    """HTTP client gọi thẳng ASGI app, với get_db trỏ về DB test và storage
    trỏ về thư mục tạm (tmp_path) để test upload/download không ảnh hưởng
    storage thật."""

    async def _override_get_db():
        async with db_sessionmaker() as session:
            yield session

    _test_storage = LocalFileStorage(root=tmp_path)

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_file_storage] = lambda: _test_storage
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()
