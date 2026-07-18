# RyanPDF — Project Rules

> Quy tắc bắt buộc khi AI assistant làm việc với codebase RyanPDF.
> Nguồn chân lý: `plan_chuan.md` tại root — luôn đọc trước khi triển khai tính năng mới.

---

## Kiến trúc — Phân lớp nghiêm ngặt

```
Router (routers/)  →  Service (services/)  →  Model (models/) + Storage (services/storage.py)
     ↕                      ↕                         ↕
Schema (schemas/)     Exception (core/)        SQLAlchemy ORM (db/)
```

- **Router**: chỉ chuyển đổi HTTP ↔ Python — KHÔNG chứa if/else nghiệp vụ.
- **Service**: validate, ownership, quota, logic nghiệp vụ — ném `AppError`.
- **Model**: SQLAlchemy ORM thuần túy, không chứa logic.
- **Schema**: Pydantic — validate input, format output.

Khi thêm tính năng mới, PHẢI tạo đủ cả 4 lớp (nếu cần).

---

## Bảo mật — KHÔNG ĐƯỢC vi phạm

1. **Chống IDOR**: `get_owned_file()` trả 404 cho cả file không tồn tại lẫn file không thuộc user — KHÔNG ĐƯỢC trả 403 (lộ sự tồn tại).
2. **Không lộ internal ID**: `users.id` (Integer) KHÔNG xuất hiện trong API response.
3. **Không lộ đường dẫn đĩa**: `storage_path`, `thumbnail_path` KHÔNG có trong response schema.
4. **JWT type check**: `get_current_user` chỉ chấp nhận `type: "access"` — refresh token dùng cho `/auth/refresh`.
5. **Magic bytes**: validate file bằng header thực tế, không tin Content-Type client.
6. **Constant-time auth**: luôn chạy `verify_password()` kể cả khi email không tồn tại.
7. **AGPL quarantine**: KHÔNG `import` thư viện AGPL (PyMuPDF, pdf2docx). Chỉ gọi binary AGPL qua `subprocess`.

---

## Coding Standards

### Python
- Python 3.12+, type hints bắt buộc, union dùng `X | None` (PEP 604).
- Ruff: `line-length = 100`, rules `E, F, I, B, UP`.
- Async everywhere: `async def`, `await`, `AsyncSession`.
- Blocking I/O → `asyncio.to_thread()` hoặc `create_subprocess_exec`.
- Docstring tiếng Việt, giải thích WHY không phải WHAT.
- Mỗi module mở đầu bằng docstring liên kết mục plan.

### Database
- PostgreSQL (prod + dev). Test: SQLite in-memory (aiosqlite).
- UUID cho tài nguyên lộ API (`files.id`, `jobs.id`). Integer nội bộ (`users.id`).
- `Mapped[]` + `mapped_column()` style (SQLAlchemy 2.0).
- Mọi thay đổi schema → tạo Alembic migration.

### API
- Prefix: `/api/v1/`. Sub-prefix: `/auth`, `/files`, `/jobs`.
- Error contract: `{"code": "STRING_CODE", "message": "...", "detail": {}}`.
- URL: kebab-case (`/save-permanent`). JSON: snake_case.
- Mọi endpoint có `response_model` trong decorator.

### Testing
- pytest + pytest-asyncio (`asyncio_mode = "auto"`).
- httpx `AsyncClient` + `ASGITransport` — không cần server chạy.
- Fixtures: `db_sessionmaker` (SQLite), `client` (override get_db + get_file_storage).
- Test IDOR: 2 user, truy cập chéo → 404.
- Test error contract: kiểm tra cả `code` + `status_code`.
- Mỗi test dùng email riêng biệt để tách biệt.

---

## Quy trình

1. Đọc `plan_chuan.md` trước khi code tính năng mới.
2. Giữ nguyên comment/docstring không liên quan đến thay đổi.
3. Chạy `pytest` sau mỗi thay đổi — toàn bộ test phải xanh.
4. Chạy `ruff check app/ tests/` trước khi hoàn thành.
5. Thêm endpoint → thêm test. Thêm model → tạo migration.
6. code những gì mình biết, không tự động suy luận
7.luôn đặt mình là 1 chuyên gia thực thụ với nhiều năm kinh nghiệm để code
8.tối ưu code khi code chức năng mới, và dự đoán, triền khai chức năng mở rộng sao cho khả thi nhất
