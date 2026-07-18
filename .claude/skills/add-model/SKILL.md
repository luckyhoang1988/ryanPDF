---
name: add-model
description: >
  Thêm SQLAlchemy model mới và tạo Alembic migration cho RyanPDF backend.
  Áp dụng đúng convention UUID/Integer, mapped_column, và naming.
---

# Skill: Thêm Model + Migration

## Khi nào dùng
Khi cần tạo bảng mới trong database hoặc thay đổi schema bảng hiện có.

## Quy trình thực hiện

### 1. Tạo model (`app/models/my_model.py`)

```python
"""Model `my_table` — mục X của plan.

Mô tả vai trò của bảng và lý do thiết kế.
"""

import datetime as dt
import uuid

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Uuid

from app.db.base import Base


class MyModel(Base):
    __tablename__ = "my_table"

    # Tài nguyên lộ ra API → UUID primary key
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    
    # Hoặc: tài nguyên nội bộ → Integer primary key
    # id: Mapped[int] = mapped_column(Integer, primary_key=True)

    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), index=True, nullable=False
    )
    
    # Timestamps chuẩn
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<MyModel id={self.id}>"
```

### 2. Đăng ký trong `models/__init__.py`

```python
from app.models.my_model import MyModel

__all__ = [
    # ... existing
    "MyModel",
]
```

**Quan trọng:** Bước này bắt buộc để `Base.metadata` biết bảng mới (Alembic autogenerate + test conftest).

### 3. Tạo Alembic migration

```bash
# Từ thư mục backend/
.venv\Scripts\python.exe -m alembic revision --autogenerate -m "add my_table"
```

Kiểm tra file migration sinh ra trong `migrations/versions/`, đảm bảo:
- `upgrade()` tạo bảng đúng
- `downgrade()` xóa bảng đúng
- Không có thao tác thừa

### 4. Chạy migration (dev)

```bash
.venv\Scripts\python.exe -m alembic upgrade head
```

### 5. Verify

```bash
# Test vẫn xanh (conftest tạo bảng từ metadata, không cần migration)
.venv\Scripts\python.exe -m pytest -v --tb=short
```

## Quy tắc thiết kế

### Primary Key
| Loại tài nguyên | PK type | Lý do |
|---|---|---|
| Lộ ra API (files, jobs) | `UUID` (`Uuid`) | Chống đoán/IDOR |
| Nội bộ (users, audit_logs) | `Integer` | Hiệu năng, không lộ ra API |

### Naming
- Tên bảng: `snake_case`, số nhiều (`users`, `files`, `jobs`)
- Tên cột: `snake_case`
- FK: `{table_singular}_id` (vd: `user_id`, `file_id`, `job_id`)
- Enum: class Python `(str, enum.Enum)`, giá trị lowercase

### Soft Delete
- Dùng `deleted_at: DateTime (Nullable)` — không xóa vật lý
- Query phải lọc `WHERE deleted_at IS NULL`

## Checklist

- [ ] Model kế thừa `Base` (từ `app/db/base`)
- [ ] Primary key đúng type (UUID cho API, Integer cho nội bộ)
- [ ] `ForeignKey` có `index=True`
- [ ] `created_at` có `server_default=func.now()`
- [ ] Đăng ký trong `models/__init__.py`
- [ ] Alembic migration đã tạo + review
- [ ] `__repr__` cho debug
- [ ] pytest xanh
