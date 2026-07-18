# RyanPDF — Backend (FastAPI)

Backend cho PDF Toolkit. Xem `../plan_chuan.md` để biết kiến trúc & phân kỳ đầy đủ.

## Yêu cầu
- Python **3.12** (production pin `python:3.12-slim` trong Docker; KHÔNG dùng 3.14).
- PostgreSQL (cho các phase có DB; endpoint `/health` chạy được không cần DB).

## Chạy local (dev)

```bash
# 1. Tạo & kích hoạt venv (Python 3.12)
py -3.12 -m venv .venv
.venv\Scripts\activate        # Windows PowerShell
# source .venv/bin/activate   # macOS/Linux

# 2. Cài dependencies (kèm nhóm dev)
pip install -e ".[dev]"

# 3. Cấu hình môi trường
copy .env.example .env         # rồi sửa giá trị

# 4. Chạy migration (cần PostgreSQL đang chạy — xem docker-compose bên dưới)
alembic upgrade head

# 5. Chạy app (1 worker — xem mục 4 của plan)
uvicorn app.main:app --reload --port 8000
```

- Health: http://localhost:8000/health
- API docs (Swagger): http://localhost:8000/docs

## Chạy full-stack bằng Docker (Postgres + backend)

Từ thư mục gốc repo (không phải `backend/`):

```bash
docker compose up --build
```

Compose tự chạy `alembic upgrade head` trước khi start uvicorn. DB bền qua volume
`pgdata`, file người dùng qua volume `storage`.

## Migration (Alembic)

```bash
alembic upgrade head                          # áp dụng tới bản mới nhất
alembic downgrade -1                          # lùi 1 bản
alembic revision --autogenerate -m "message"  # sinh migration từ thay đổi model
alembic upgrade head --sql                    # xem SQL (offline, không cần DB)
```

DSN lấy từ `app.core.config.settings` (không đặt trong `alembic.ini`).

## Endpoints xác thực (`/api/v1/auth`)

| Method | Path        | Mô tả                                  |
|--------|-------------|----------------------------------------|
| POST   | `/register` | Đăng ký (201). Trùng email → 409 `EMAIL_EXISTS` |
| POST   | `/login`    | Đăng nhập (OAuth2 form) → access + refresh token |
| POST   | `/refresh`  | Làm mới token (rotation)               |
| GET    | `/me`       | Hồ sơ user hiện tại (cần Bearer access token) |

## Test

```bash
pytest
```

Test dùng SQLite in-memory (không cần Postgres); production/migration dùng PostgreSQL.

## Cấu trúc

```
app/
  main.py            # khởi tạo FastAPI, CORS, error contract handler
  core/              # config, security (JWT/bcrypt), dependencies, exceptions
  db/                # base (DeclarativeBase), session (async engine)
  models/            # ORM models (user, ...)
  schemas/           # Pydantic schemas (common: error/health, ...)
  routers/           # health (+ auth/files/jobs ở phase sau)
tests/               # pytest
```

## Trạng thái hiện tại
Phase 0 — foundation:
- [x] Khung app + CORS + error contract thống nhất `{code, message, detail}`
- [x] Config qua pydantic-settings (`.env`)
- [x] Async SQLAlchemy engine/session + model `users`
- [x] Tiện ích JWT/bcrypt + `get_current_user` (chống IDOR)
- [x] `/health` + smoke test

Phase 0.5 — auth + hạ tầng DB:
- [x] docker-compose (PostgreSQL 16) + auto `alembic upgrade head`
- [x] Alembic (async env.py) + migration bảng `users`
- [x] Router auth: register / login / refresh / me (13 test)
- [ ] Router files/jobs + storage abstraction + tool logic — đợt kế tiếp
- [ ] Frontend (React + Vite) + Nginx — đợt kế tiếp
