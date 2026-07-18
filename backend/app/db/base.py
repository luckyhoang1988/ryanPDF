"""Declarative base cho toàn bộ ORM model.

Mọi model kế thừa `Base`. Import các model vào `app.models.__init__` để
`Base.metadata` nhận diện đầy đủ bảng (phục vụ Alembic autogenerate sau này).
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class cho tất cả bảng."""
