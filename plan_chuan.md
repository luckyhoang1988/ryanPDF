# Kế hoạch triển khai chuẩn: Webapp PDF Toolkit (RyanPDF)

> Bản chuẩn (canonical) để triển khai. Mọi quyết định kiến trúc, giấy phép và bảo mật đã được chốt. Dùng làm nguồn tham chiếu duy nhất khi build.

---

## 1. Bối cảnh & phạm vi

Dự án mới hoàn toàn (`d:\15.Python\python-project\RyanPDF`). App shell: sidebar trái (Tìm kiếm, Mở từ máy, Tệp của tôi, Google Drive), vùng thả PDF ở giữa, Tool Palette bên phải chia 3 nhóm (ĐỀ XUẤT, KÝ, BẢO MẬT).

**Quyết định kiến trúc:**
- **Backend:** FastAPI (async, Pydantic validate, tự sinh OpenAPI).
- **Frontend:** React + Vite (TypeScript), SPA tách biệt, giao tiếp REST.
- **Phạm vi MVP:** Merge, Split, Compress, Rotate, Delete pages, Image→PDF, PDF→Image.
- **PDF→Word / Word→PDF:** **Word→PDF vào MVP** (LibreOffice, sạch giấy phép). **PDF→Word đưa sang Phase 2** để tránh phụ thuộc AGPL của PyMuPDF (xem mục 3); sẽ chốt hướng khi có mô hình thương mại.
- **Lưu trữ:** server-side, có tài khoản + không gian lưu lâu dài ("Tệp của tôi").

---

## 2. Kiến trúc & giao tiếp

```
RyanPDF/
├── backend/             # FastAPI + data services
├── frontend/            # React (Vite) SPA
├── nginx/               # reverse proxy + TLS + route /api
└── docker-compose.yml
```

1. **REST/JSON** qua reverse proxy Nginx (route `/api` → backend, phần còn lại → SPA build).
2. **Upload tập trung:** `POST /api/files` (multipart) → cấp **UUIDv4** (chống IDOR), tái sử dụng bằng `file_id`.
3. **Job bất đồng bộ:** tác vụ nặng trả về ngay `job_id` + `status=pending`; FE poll trạng thái.
4. **Auth:** JWT qua `Authorization: Bearer <token>`.
5. **CORS:** allow-origin cụ thể cho domain FE; không dùng `*` ở production.

---

## 3. Thư viện & giấy phép (đã chốt)

**Nguyên tắc:** *import thư viện AGPL* = rủi ro phái sinh (tránh); *gọi binary qua subprocess* = mere aggregation (chấp nhận cho SaaS closed-source).

| Thao tác | Thư viện / Công nghệ | Giấy phép | Ghi chú |
| :--- | :--- | :--- | :--- |
| Merge / Split / Rotate / Delete / Encrypt | **pikepdf** (qpdf) | MPL-2.0 / Apache | Chịu lỗi cấu trúc tốt hơn pypdf; dùng chung cho bảo mật Phase 2 |
| Compress | **Ghostscript** (subprocess) | AGPL (dùng qua subprocess) | `-sDEVICE=pdfwrite -dPDFSETTINGS=...` |
| PDF → Image | **pdf2image** + Poppler (subprocess) | MIT + GPL(subprocess) | Thay PyMuPDF để tránh AGPL-import |
| Image → PDF | **img2pdf** | LGPL | Thuần Python, lossless |
| Word → PDF | **LibreOffice headless** (subprocess) | MPL/LGPL | `soffice --headless --convert-to pdf`; cold-start 2–5s, cần Semaphore |

**PDF → Word (Phase 2, chưa cài ở MVP):** không dùng `pdf2docx` vì nó phụ thuộc PyMuPDF (AGPL). Khi làm, chốt 1 trong 2:
- Mua license thương mại PyMuPDF (Artifex) → chất lượng cao, sạch pháp lý; **hoặc**
- LibreOffice `--convert-to docx` → miễn phí nhưng chất lượng thấp hơn (import qua Draw).

**Định hướng Phase sau:** pikepdf `encrypt()`/Permissions; reportlab overlay + pikepdf merge (watermark/stamp, reportlab BSD); pyHanko ký số (MIT); ocrmypdf (OCR — bundle Tesseract+Ghostscript qua subprocess).

---

## 4. Xử lý bất đồng bộ & bảo vệ tài nguyên

**Cơ chế thực thi:**
- **MVP:** `BackgroundTasks` của FastAPI, chạy **1 worker Uvicorn duy nhất** (vì `asyncio.Semaphore` chỉ giới hạn concurrency trong 1 process — nhiều worker sẽ vô hiệu semaphore, nguy cơ OOM).
- **Offload blocking:** mọi subprocess chạy qua `asyncio.to_thread(...)` hoặc `create_subprocess_exec` để không chặn event loop.
- **Phase 2:** chuyển sang **arq + Redis** worker độc lập (điều kiện để scale nhiều worker / OCR nặng).

**Quản trị rủi ro (bắt buộc):**
1. **Semaphore** giới hạn số subprocess nặng (gs, soffice) chạy đồng thời → chống OOM.
2. **Subprocess timeout** (vd 60s); quá hạn → kill + job `failed`, giải phóng RAM/CPU.
3. **Validation:** kiểm tra **MIME type thực tế** (không chỉ đuôi file) + size limit 50MB/file.
4. **Reconcile job mồ côi:** startup hook đánh dấu mọi job `running` → `failed` khi khởi động (tránh kẹt khi restart giữa chừng).
5. **Rate limiting:** giới hạn tần suất `POST /api/files` và `/api/jobs` (slowapi hoặc tại Nginx).
6. **Sanitize PDF:** pikepdf xóa `/OpenAction`, JavaScript, embedded files trước khi đưa vào gs/soffice.

**Chỉ tiêu phi chức năng (NFR — mục tiêu MVP, dùng để cấu hình Semaphore/timeout):**

| Chỉ tiêu | Mục tiêu MVP | Ghi chú |
| :-- | :-- | :-- |
| Người dùng đồng thời | ~50–100 | Nội bộ/SMB nhỏ |
| Tool nhẹ (merge/rotate/delete/split) | < 3s | Xử lý trong request/nền nhanh |
| Tool nặng (compress/word_to_pdf/pdf_to_image) | < 30s | Nếu > timeout 60s → `failed` |
| Subprocess đồng thời tối đa (Semaphore) | 2 | Tùy RAM server; tăng dần khi có arq |
| Kích thước hàng đợi job chờ | ≤ 20 | Vượt → trả `RATE_LIMITED`(429) |
| Tỉ lệ job `success` | ≥ 98% | Không tính file input hỏng |
| Uptime | ≥ 99% | Sau khi lên arq+Redis |

---

## 5. Vòng đời & quota dữ liệu

1. **Phân loại:** *Tệp lưu chủ động* ("Tệp của tôi") vs *Tệp tạm / kết quả Job*.
2. **Cleanup tự động:** Cron job hằng ngày Hard Delete file tạm không được "Lưu vào Tệp của tôi" sau **24h**.
3. **Quota tổng per-user:** cột `storage_quota_bytes`; kiểm tra tổng dung lượng permanent trước khi cho lưu (chống phình đĩa).

---

## 6. Mô hình dữ liệu

**Database:** **PostgreSQL cho cả dev lẫn prod** (docker-compose) — đúng chuẩn stack, tránh lệch UUID/migration của SQLite. UUID dùng `sqlalchemy.Uuid`. Alembic quản lý migration.

```
users:
  - id: Integer (PK)                    # nội bộ, không lộ ra API
  - email: String (Unique, Indexed)
  - hashed_password: String
  - full_name: String
  - is_active: Boolean
  - storage_quota_bytes: BigInteger
  - created_at: DateTime

files:
  - id: UUID (PK)
  - user_id: Integer (FK, Indexed)
  - original_filename / storage_path / mime_type: String
  - size_bytes: BigInteger
  - page_count: Integer (Nullable)
  - source: Enum('upload','job_output')
  - is_permanent: Boolean (default False)
  - thumbnail_path: String (Nullable)
  - created_at: DateTime
  - deleted_at: DateTime (Nullable, soft delete)

jobs:
  - id: UUID (PK)
  - user_id: Integer (FK)
  - tool: Enum(merge, split, compress, rotate, delete_pages, pdf_to_image, image_to_pdf, word_to_pdf)
  - status: Enum(pending, running, success, failed)
  - params: JSON
  - error_message: String (Nullable)
  - created_at / started_at / finished_at: DateTime

job_input_files:  { job_id FK, file_id FK, order_index }
job_output_files: { job_id FK, file_id FK }

audit_logs:
  - id: BigInteger (PK)
  - user_id: Integer (FK, Nullable)
  - action: Enum(login, upload, download, delete, save_permanent, job_create)
  - target_type / target_id: String
  - ip: String (Nullable)
  - created_at: DateTime (Indexed)
```

**Storage abstraction:** lớp `FileStorage` (`save/open/delete/url_for`). MVP: `LocalFileStorage` → `backend/storage/{user_id}/{file_id}.{ext}` (gitignored, Docker Volume). Tương lai: `S3FileStorage` (S3/MinIO) không đổi logic service.

---

## 7. Auth & chống IDOR

- **Auth:** `passlib[bcrypt]` + `python-jose` (JWT). Endpoint: `register`, `login`, `refresh`, `me` + dependency `get_current_user`.
- **Token:** access token TTL ngắn (15–30 phút) + **refresh token** (TTL dài, xoay vòng). FE lưu token: ưu tiên httpOnly cookie (chống XSS, cần chống CSRF) hoặc memory + refresh; **không** localStorage.
- **Chống IDOR:** mọi router (đặc biệt `/api/files/{id}/download`, `/api/jobs`) kiểm tra sở hữu:
  ```python
  if file.user_id != current_user.id:
      raise HTTPException(status_code=403, detail="Quyền truy cập bị từ chối.")
  ```

---

## 8. Cấu trúc thư mục

```
RyanPDF/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/         # config.py, security.py, dependencies.py
│   │   ├── db/           # base.py, session.py
│   │   ├── models/       # user.py, file.py, job.py
│   │   ├── schemas/      # auth.py, user.py, file.py, job.py
│   │   ├── routers/      # auth.py, files.py, jobs.py, health.py
│   │   └── services/
│   │       ├── storage.py       # Lớp trừu tượng FileStorage
│   │       ├── job_runner.py    # Dispatcher: job.tool -> dịch vụ lõi
│   │       └── pdf/
│   │           ├── merge.py
│   │           ├── split.py
│   │           ├── compress.py
│   │           ├── rotate.py
│   │           ├── delete_pages.py
│   │           ├── convert_word_to_pdf.py
│   │           ├── convert_pdf_to_image.py   # + logic sinh thumbnail
│   │           └── convert_image_to_pdf.py
│   ├── alembic/
│   ├── storage/          # .gitignore
│   ├── tests/            # pytest + fixtures
│   ├── pyproject.toml
│   └── Dockerfile
│
├── frontend/
│   ├── src/
│   │   ├── main.tsx / App.tsx / routes.tsx
│   │   ├── api/          # client.ts, auth.ts, files.ts, jobs.ts
│   │   ├── components/
│   │   │   ├── layout/   # AppShell, Sidebar, ToolPalette, ToolCard
│   │   │   ├── upload/   # DropZone, FileList
│   │   │   ├── jobs/     # JobStatusBadge, JobProgressToast
│   │   │   └── auth/     # LoginForm, RegisterForm
│   │   ├── pages/        # HomePage, MyFilesPage, ToolPage, LoginPage, RegisterPage
│   │   ├── hooks/        # useAuth.ts, useJobPolling.ts
│   │   └── types/        # api.ts
│   ├── index.html / vite.config.ts / package.json
├── nginx/
└── docker-compose.yml
```

---

## 9. API

**Quy ước chung:** mọi endpoint dưới prefix `/api/v1` (versioning). Mọi lỗi trả về **error contract thống nhất**:
```json
{ "code": "STRING_ERROR_CODE", "message": "Mô tả cho người dùng", "detail": {} }
```
Mã lỗi chuẩn: `INVALID_INPUT`(422) · `UNAUTHORIZED`(401) · `FORBIDDEN`(403) · `NOT_FOUND`(404) · `FILE_TOO_LARGE`(413) · `UNSUPPORTED_MEDIA`(415) · `QUOTA_EXCEEDED`(409) · `RATE_LIMITED`(429) · `JOB_FAILED`(500).

**Auth:** `POST /api/auth/register` · `POST /api/auth/login` · `POST /api/auth/refresh` · `GET /api/auth/me`

**Files:**
- `POST /api/files` — upload multipart, cấp UUIDv4; **sinh thumbnail chạy nền** (không chặn response).
- `GET /api/files` · `GET /api/files/{id}` · `GET /api/files/{id}/download` (check token + owner)
- `POST /api/files/{id}/save-permanent` (check quota) · `DELETE /api/files/{id}` (soft delete)

**Jobs (dispatcher):**
- `POST /api/jobs` — body `{tool, input_file_ids, params}`, Pydantic validate theo từng tool (vd `split`: `{mode, ranges}`; `compress`: `{quality}`) → trả `{id, status:'pending'}`.
- `GET /api/jobs/{id}` — trạng thái + `output_file_ids` khi `success`.

**Health:** `GET /health` — cho Docker healthcheck / load balancer.

---

## 10. UX

1. **UI Shell hoàn chỉnh** 3 nhóm tool; tính năng ngoài MVP để Disabled + nhãn "Sắp ra mắt".
2. **TanStack Query** quản lý server state (auth, files, jobs).
3. **Polling backoff:** tool nhanh (merge/rotate) 1–2s; tool nặng (Word→PDF) giãn 5s→10s→20s.
4. **Thumbnail xem trước** cho Split/Rotate/Delete (dùng `thumbnail_path` sinh nền lúc upload).

---

## 11. Phân kỳ triển khai

**Phase 0 — Khung & Auth (~2 tuần):** FastAPI + SQLAlchemy + Alembic + PostgreSQL dev; Dockerfile; bảng `users`, JWT + refresh, `get_current_user`; React+Vite+Router+TanStack Query+Axios+AuthContext; UI Shell tĩnh; `/health`.

**Phase 1 — Files + tool MVP lõi (~4–5 tuần):**
1. Bảng `files`, `LocalFileStorage`, API Upload/List/Download/Delete, quota check, thumbnail nền.
2. FE: DropZone, FileList, MyFilesPage.
3. Job system: bảng `jobs`, `POST /api/jobs` dispatcher, `BackgroundTasks` (1 worker) + Semaphore + timeout + reconcile mồ côi; FE Job Polling.
4. Tool theo độ khó tăng dần: **Merge → Rotate → Delete → Split** → **Image→PDF** → **PDF→Image (+thumbnail)** → **Compress (gs)** → **Word→PDF (LibreOffice)**.
5. Cleanup 24h (Hard Delete).

**Phase 2 — Bảo mật/Ký + hạ tầng (~4 tuần):** pikepdf encrypt+Permissions, sanitize metadata, flatten, unlock form; reportlab+pikepdf watermark/stamp; pyHanko ký số; **PDF→Word** (chốt license); chuyển sang arq+Redis; nghiên cứu SSE thay polling.

**Phase 3 — OCR & mở rộng (~4 tuần):** ocrmypdf+tesseract; Redact bằng can thiệp content stream (pikepdf); Compare (render pdf2image + diff); Google Drive OAuth Picker + tìm kiếm toàn cục.

---

## 12. DevOps

**docker-compose:**
- `nginx` — reverse proxy, TLS, route `/api` → backend, serve SPA build.
- `backend` — Uvicorn (1 worker MVP); Dockerfile cài `ghostscript`, `libreoffice`, `poppler-utils` (+ `tesseract-ocr` từ Phase 3).
- `frontend` — build tĩnh.
- `db` — PostgreSQL (cả dev & prod).
- `redis` + `worker` — từ Phase 2.

**Volumes bền vững (tối thiểu 2):** `backend/storage/` và data PostgreSQL. Mất 1 trong 2 = hỏng "Tệp của tôi".

**Secrets & cấu hình:** mọi bí mật (JWT secret, DB creds, Sentry DSN) nạp qua biến môi trường (`.env` gitignored, `.env.example` mẫu commit); production dùng secret manager của hạ tầng. Không hardcode.

**CI/CD:** pipeline (GitHub Actions) chạy `lint → pytest → build Docker image → deploy`. Chặn merge nếu test/lint fail.

**Backup & khôi phục:**
- PostgreSQL: `pg_dump` hằng ngày; **RPO ≤ 24h, RTO ≤ 2h**.
- `storage/`: snapshot volume hằng ngày (chỉ áp dụng cho file `is_permanent=true`; file tạm không cần backup).

**Observability:** structured logging (JSON) + Sentry; **audit log** ghi hành động nhạy cảm (login, upload, download, delete, save_permanent, job_create) vào bảng `audit_logs`.

---

## 13. Nghiệm thu

- **Phase 0:** register/login OK; `GET /api/auth/me` trả đúng user; refresh token hoạt động; AppShell đúng bố cục.
- **Từng tool (Phase 1+):** upload PDF thật → cấu hình → job tự chuyển `success` → tải xuống → kiểm tra trực quan (thứ tự ghép, dung lượng nén giảm rõ, xoay/xóa chính xác).
- **Automated test:** `pytest` cho từng `services/pdf/*.py`, fixtures PDF nhỏ tại `tests/fixtures/`; thêm test IDOR (user A không tải được file user B) và test quota.
- **Error contract:** mọi lỗi trả đúng cấu trúc `{code, message, detail}` với mã HTTP tương ứng.
- **Audit:** các hành động nhạy cảm được ghi vào `audit_logs`.
- **Hạ tầng:** build Docker image thành công, container đủ binary (`soffice --version`, `gs --version`, `pdftoppm -v`) trước khi kết thúc Phase 1.
