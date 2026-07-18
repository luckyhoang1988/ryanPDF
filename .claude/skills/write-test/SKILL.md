---
name: write-test
description: >
  Viết test cho RyanPDF backend theo đúng pattern hiện có: pytest-asyncio,
  httpx AsyncClient, IDOR check, error contract, và quota test.
---

# Skill: Viết Test

## Khi nào dùng
Khi cần viết test cho endpoint/service mới, hoặc bổ sung test cho code hiện có.

## Setup hiện có

- **Framework:** pytest + pytest-asyncio (`asyncio_mode = "auto"`)
- **HTTP:** httpx `AsyncClient` + `ASGITransport` (ASGI trực tiếp, không cần server)
- **DB:** SQLite in-memory (aiosqlite, `StaticPool`)
- **Storage:** `LocalFileStorage(tmp_path)` — thư mục tạm tự dọn

### Fixtures (`tests/conftest.py`)
```python
db_sessionmaker  # async_sessionmaker → SQLite in-memory
client           # AsyncClient (override get_db + get_file_storage)
```

## Template test endpoint

```python
"""Test mô tả module — liên kết plan mục X.

Trọng tâm: IDOR, error contract, validation.
"""

import io
import uuid

from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.user import User

AUTH = "/api/v1/auth"
MY_ENDPOINT = "/api/v1/my-resource"


# --- Helpers ---

async def _register_and_login(
    client: AsyncClient, email: str, password: str = "s3cret-password"
) -> dict[str, str]:
    """Đăng ký + đăng nhập, trả về headers Authorization."""
    await client.post(
        f"{AUTH}/register",
        json={"email": email, "password": password, "full_name": "Test User"},
    )
    login = await client.post(
        f"{AUTH}/login", data={"username": email, "password": password}
    )
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


# --- Happy path ---

async def test_create_resource_success(client: AsyncClient) -> None:
    headers = await _register_and_login(client, "user@example.com")
    resp = await client.post(MY_ENDPOINT, headers=headers, json={...})
    assert resp.status_code == 201
    data = resp.json()
    # Kiểm tra response fields...


# --- Auth ---

async def test_requires_auth(client: AsyncClient) -> None:
    """Endpoint yêu cầu token → 401 khi không có."""
    resp = await client.get(MY_ENDPOINT)
    assert resp.status_code == 401
    assert resp.json()["code"] == "UNAUTHORIZED"


# --- IDOR ---

async def test_idor_returns_404(client: AsyncClient) -> None:
    """User B truy cập tài nguyên user A → 404 (KHÔNG 403)."""
    alice = await _register_and_login(client, "alice@example.com")
    bob = await _register_and_login(client, "bob@example.com")

    # Alice tạo resource
    created = await client.post(MY_ENDPOINT, headers=alice, json={...})
    resource_id = created.json()["id"]

    # Bob truy cập → 404
    resp = await client.get(f"{MY_ENDPOINT}/{resource_id}", headers=bob)
    assert resp.status_code == 404
    assert resp.json()["code"] == "NOT_FOUND"


# --- Validation ---

async def test_invalid_input_returns_422(client: AsyncClient) -> None:
    headers = await _register_and_login(client, "invalid@example.com")
    resp = await client.post(MY_ENDPOINT, headers=headers, json={"bad": "data"})
    assert resp.status_code == 422
    assert resp.json()["code"] == "INVALID_INPUT"


# --- Quota (khi cần) ---

async def test_quota_exceeded(
    client: AsyncClient, db_sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """Vượt quota → 409 QUOTA_EXCEEDED."""
    headers = await _register_and_login(client, "quota@example.com")
    # ... tạo resource ...

    # Hạ quota qua DB
    async with db_sessionmaker() as session:
        await session.execute(
            update(User).where(User.email == "quota@example.com").values(
                storage_quota_bytes=1  # rất nhỏ
            )
        )
        await session.commit()

    resp = await client.post(f"{MY_ENDPOINT}/save-permanent", headers=headers)
    assert resp.status_code == 409
    assert resp.json()["code"] == "QUOTA_EXCEEDED"
```

## Quy tắc viết test

1. **Tên test**: `test_<hành_vi>` — mô tả kết quả mong đợi, không mô tả implementation.
2. **Email riêng biệt**: mỗi test dùng email khác nhau để tách biệt hoàn toàn.
3. **Error contract**: luôn kiểm tra cả `status_code` VÀ `resp.json()["code"]`.
4. **IDOR**: tạo 2 user (alice/bob), truy cập chéo → phải trả 404 (không 403).
5. **Quota**: dùng `db_sessionmaker` fixture để cập nhật quota DB trực tiếp.
6. **Không mock quá mức**: test qua HTTP (integration) > mock service.
7. **File upload test**: dùng `MINIMAL_PDF` constant (bytes bắt đầu `%PDF-`).

## Chạy test

```bash
# Toàn bộ
.venv\Scripts\python.exe -m pytest -v --tb=short

# Một file
.venv\Scripts\python.exe -m pytest tests/test_files.py -v --tb=short

# Một test cụ thể
.venv\Scripts\python.exe -m pytest tests/test_files.py::test_idor_get_file_returns_404 -v
```

## Checklist

- [ ] Happy path (200/201)
- [ ] Auth required (401)
- [ ] IDOR (404, không 403)
- [ ] Validation error (422 + INVALID_INPUT)
- [ ] Error contract (`{code, message, detail}`)
- [ ] Không lộ internal fields trong response
- [ ] Email riêng biệt cho mỗi test
- [ ] Tất cả test xanh
