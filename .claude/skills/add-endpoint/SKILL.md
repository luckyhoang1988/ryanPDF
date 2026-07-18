---
name: add-endpoint
description: >
  Tạo endpoint API mới cho RyanPDF backend theo đúng kiến trúc phân lớp
  (Router → Service → Schema). Dùng khi cần thêm route mới vào hệ thống.
---

# Skill: Thêm Endpoint API

## Khi nào dùng
Khi cần tạo một API endpoint mới (vd: thêm route cho jobs, thêm endpoint download thumbnail...).

## Quy trình thực hiện

### 1. Xác định yêu cầu
- Method (GET/POST/PUT/DELETE) + path
- Request body / query params
- Response format
- Cần auth không? (`CurrentUser` dependency)
- Liên kết mục nào trong `plan_chuan.md`?

### 2. Tạo/cập nhật Schema (`app/schemas/`)

```python
# Pydantic model — KHÔNG lộ internal field (storage_path, user internal id)
from pydantic import BaseModel, ConfigDict

class MyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    # fields...
```

### 3. Tạo/cập nhật Service (`app/services/`)

```python
# Logic nghiệp vụ — validate, ownership check, quota...
# Ném AppError (từ core/exceptions.py) khi lỗi
from app.core.exceptions import NotFoundError, ForbiddenError

async def my_operation(db: AsyncSession, *, user_id: int, ...) -> Model:
    # Kiểm tra ownership: trả 404 (KHÔNG 403) nếu không phải owner
    ...
```

### 4. Tạo/cập nhật Router (`app/routers/`)

```python
from typing import Annotated
from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import CurrentUser
from app.db.session import get_db

router = APIRouter(prefix="/my-resource", tags=["my-resource"])
DbSession = Annotated[AsyncSession, Depends(get_db)]

@router.post(
    "",
    response_model=MyResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Mô tả ngắn",
)
async def create_thing(
    current_user: CurrentUser,
    db: DbSession,
    payload: MyRequest,
) -> MyResponse:
    result = await my_service.create(db, user_id=current_user.id, ...)
    return MyResponse.model_validate(result)
```

### 5. Đăng ký router trong `main.py`

```python
from app.routers import my_resource
app.include_router(my_resource.router, prefix=settings.API_V1_PREFIX)
```

### 6. Viết test (`tests/test_my_resource.py`)

Bắt buộc test:
- Happy path (200/201)
- Auth required (401 khi không có token)
- IDOR (user B truy cập tài nguyên user A → 404)
- Validation error (422)
- Error contract (`{code, message, detail}`)

### 7. Verify

```bash
.venv\Scripts\python.exe -m pytest tests/ -v --tb=short
.venv\Scripts\python.exe -m ruff check app/ tests/
```

## Checklist cuối cùng

- [ ] Schema không lộ `storage_path`, `thumbnail_path`, `users.id`
- [ ] Router có `response_model` + `status_code` + `summary`
- [ ] Service kiểm tra ownership trả 404 (không 403)
- [ ] Error dùng `AppError` subclass (từ `core/exceptions.py`)
- [ ] Test cover IDOR + error contract
- [ ] `main.py` đã include router
- [ ] Ruff + pytest xanh
