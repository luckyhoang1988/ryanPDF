# RyanPDF — Claude Code Instructions

> Hướng dẫn dành cho AI assistant khi làm việc với codebase RyanPDF.
> Tham chiếu chính: `plan_chuan.md` (bản canonical).

---

## Tổng quan dự án

**RyanPDF** là webapp PDF Toolkit: upload → chọn tool → xử lý → tải kết quả.

- **Backend:** FastAPI (async) + SQLAlchemy 2.0 (async) + PostgreSQL + Alembic.
- **Frontend:** React + Vite + TypeScript (chưa triển khai — Phase 0).
- **Deploy:** Docker Compose (nginx → backend → db).

Trạng thái hiện tại: **Phase 0-1** — Auth + Files + chuẩn bị Job system.

---

## Cấu trúc thư mục

```
RyanPDF/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app factory + exception handlers
│   │   ├── core/                # config, security (JWT/bcrypt), dependencies, exceptions
│   │   ├── db/                  # base.py (Base), session.py (engine + get_db)
│   │   ├── models/              # SQLAlchemy ORM (user.py, file.py)
│   │   ├── schemas/             # Pydantic request/response (auth.py, file.py, common.py)
│   │   ├── routers/             # HTTP endpoints (auth.py, files.py, health.py)
│   │   └── services/            # Business logic (auth_service.py, file_service.py, storage.py)
│   ├── migrations/              # Alembic
│   ├── storage/                 # .gitignored — file lưu trữ cục bộ
│   ├── tests/                   # pytest (conftest.py, test_auth.py, test_files.py, test_health.py)
│   ├── .env / .env.example
│   └── pyproject.toml
├── plan_chuan.md                # Bản kế hoạch canonical — ĐỌC TRƯỚC khi code
└── docker-compose.yml
```

---

## Kiến trúc & quy tắc

### Phân lớp (NGHIÊM NGẶT)

```
Router → Service → Model/Storage
  ↓         ↓           ↓
Schema   Exception    SQLAlchemy ORM
```

- **Router** (`routers/`): chỉ chuyển đổi HTTP ↔ Python. KHÔNG chứa logic nghiệp vụ.
- **Service** (`services/`): validate, kiểm tra ownership/quota, gọi storage. Ném `AppError`.
- **Model** (`models/`): SQLAlchemy ORM thuần, không logic.
- **Schema** (`schemas/`): Pydantic — validate input + format output.

### Error Contract

Mọi lỗi trả JSON: `{"code": "STRING_CODE", "message": "...", "detail": {}}`.

Định nghĩa lỗi tại `core/exceptions.py` — kế thừa `AppError`:
- `INVALID_INPUT` (422), `UNAUTHORIZED` (401), `FORBIDDEN` (403), `NOT_FOUND` (404)
- `FILE_TOO_LARGE` (413), `UNSUPPORTED_MEDIA` (415), `QUOTA_EXCEEDED` (409)
- `RATE_LIMITED` (429), `JOB_FAILED` (500), `EMAIL_EXISTS` (409)

Handler trong `main.py` tự động chuyển `AppError` → JSON response.

### Bảo mật — KHÔNG ĐƯỢC vi phạm

1. **Chống IDOR**: `get_owned_file()` trả 404 (KHÔNG 403) khi file không thuộc user hoặc không tồn tại — hai trường hợp phải giống hệt nhau.
2. **Không lộ internal ID**: `users.id` (Integer) KHÔNG bao giờ xuất hiện trong API response. File dùng UUID.
3. **Không lộ đường dẫn đĩa**: `storage_path`, `thumbnail_path` KHÔNG nằm trong response schema.
4. **JWT phân biệt type**: access token (`type: "access"`) vs refresh token (`type: "refresh"`). `get_current_user` chỉ chấp nhận `type: "access"`.
5. **Validate magic bytes**: không tin Content-Type client gửi lên — kiểm tra header thực tế của file.
6. **Constant-time auth**: `authenticate()` luôn chạy `verify_password()` kể cả khi email không tồn tại (chống timing attack).

### Dependency Injection

```python
# DB session
DbSession = Annotated[AsyncSession, Depends(get_db)]

# User hiện tại (đã xác thực)
CurrentUser = Annotated[User, Depends(get_current_user)]  # từ core/dependencies.py

# File storage
FileStorageDep = Annotated[FileStorage, Depends(get_file_storage)]  # từ services/storage.py
```

---

## Coding Conventions

### Python

- **Python 3.12**, type hints bắt buộc (PEP 604 union: `str | None`).
- **Ruff** lint: `line-length = 100`, rules `E, F, I, B, UP`.
- Async everywhere: `async def`, `await`, `AsyncSession`.
- Blocking I/O (đĩa, subprocess) → `asyncio.to_thread()` hoặc `create_subprocess_exec`.
- Docstring tiếng Việt, comment giải thích WHY (không WHAT).
- Mỗi module mở đầu bằng docstring mô tả trách nhiệm + liên kết mục plan.

### Database

- **PostgreSQL** production + dev (docker-compose). Test dùng **SQLite in-memory** (aiosqlite).
- UUID cho tài nguyên lộ ra API (`files.id`, `jobs.id`). Integer cho nội bộ (`users.id`).
- `sqlalchemy.Uuid` type, `mapped_column`, `Mapped[]` style (SQLAlchemy 2.0 declarative).
- Migration qua Alembic (`backend/migrations/`).

### API

- Prefix: `/api/v1/` — router khai báo sub-prefix (`/auth`, `/files`, `/jobs`).
- Response model luôn khai báo trong decorator `@router.get(..., response_model=...)`.
- Upload: `POST /api/v1/files` (multipart), cấp UUID.
- Naming: kebab-case cho URL path (`/save-permanent`), snake_case cho JSON field.

---

## Testing

### Setup

```bash
# Chạy trong backend/
.venv\Scripts\python.exe -m pytest -v --tb=short
```

- **Framework:** pytest + pytest-asyncio (`asyncio_mode = "auto"`).
- **HTTP client:** httpx `AsyncClient` + `ASGITransport` (gọi thẳng ASGI, không cần server).
- **DB test:** SQLite in-memory, `StaticPool` — mỗi test function có DB sạch.
- **Storage test:** `LocalFileStorage(tmp_path)` — mỗi test có thư mục riêng, tự dọn.

### Fixtures (conftest.py)

```python
db_sessionmaker  # async_sessionmaker → SQLite in-memory, tạo bảng tự động
client           # AsyncClient + override get_db + override get_file_storage
```

### Quy tắc viết test

1. Tên test mô tả hành vi, không mô tả implementation: `test_idor_get_file_returns_404`.
2. Kiểm tra **error contract** (`code`, `status_code`) chứ không chỉ status code.
3. Test IDOR: luôn tạo 2 user (alice/bob), user B truy cập tài nguyên user A → 404.
4. Test quota: dùng `_set_quota()` helper cập nhật DB trực tiếp qua `db_sessionmaker`.
5. Mỗi test tự đăng ký + đăng nhập user riêng (email khác nhau) để tách biệt hoàn toàn.

---

## Thư viện PDF (đã chốt giấy phép)

| Thao tác | Thư viện | Giấy phép | Ghi chú |
|---|---|---|---|
| Merge/Split/Rotate/Delete/Encrypt | **pikepdf** | MPL-2.0 | Import trực tiếp OK |
| Compress | **Ghostscript** | AGPL | **Chỉ gọi qua subprocess** |
| PDF → Image | **pdf2image** + Poppler | MIT + GPL | **Subprocess** |
| Image → PDF | **img2pdf** | LGPL | Import OK |
| Word → PDF | **LibreOffice** | MPL/LGPL | **Subprocess**, cần Semaphore |

⚠️ **KHÔNG import thư viện AGPL** (PyMuPDF, pdf2docx). Chỉ gọi binary AGPL qua subprocess.

---

## Quy trình làm việc

1. **Đọc `plan_chuan.md`** trước khi triển khai tính năng mới — đây là nguồn chân lý duy nhất.
2. **Giữ nguyên docstring/comment** không liên quan đến thay đổi đang làm.
3. **Chạy `pytest`** sau mỗi thay đổi — 33 test hiện có phải luôn xanh.
4. **Chạy `ruff check app/ tests/`** trước commit.
5. Khi thêm endpoint mới → thêm test tương ứng tại `tests/`.
6. Khi thêm model mới → tạo Alembic migration.

---

## Phase hiện tại & tiếp theo

**Đã hoàn thành:**
- ✅ Phase 0: Auth (register/login/refresh/me) + JWT + get_current_user
- ✅ Files: Upload/List/Get/Download/Save-permanent/Delete + IDOR protection + quota
- ✅ Tests: auth (11), files (20), health (2) = 33 tests

**Sắp tới (Phase 1):**
- [ ] Job system: model `jobs` + `job_input_files` + `job_output_files`
- [ ] `POST /api/v1/jobs` dispatcher + `BackgroundTasks` + Semaphore + timeout
- [ ] Tool PDF: Merge → Rotate → Delete → Split → Image→PDF → PDF→Image → Compress → Word→PDF
- [ ] Cleanup 24h (hard delete file tạm)
- [ ] Frontend: React + Vite + TanStack Query
