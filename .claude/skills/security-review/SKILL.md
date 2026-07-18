---
name: security-review
description: >
  Rà soát bảo mật code RyanPDF: IDOR, path traversal, injection, AGPL compliance,
  thông tin rò rỉ qua API response, timing attack.
---

# Skill: Security Review

## Khi nào dùng
Trước khi merge code mới, hoặc khi cần audit bảo mật một phần codebase.

## Checklist rà soát

### 1. IDOR (Insecure Direct Object Reference)
- [ ] Mọi endpoint truy cập tài nguyên có kiểm tra `user_id == current_user.id`?
- [ ] Trả 404 (KHÔNG 403) khi tài nguyên không thuộc user? (chống enumeration)
- [ ] File id dùng UUID (không phải Integer tuần tự)?
- [ ] Có test IDOR (2 user, truy cập chéo)?

### 2. Thông tin rò rỉ (Information Disclosure)
- [ ] Response schema KHÔNG chứa `storage_path`, `thumbnail_path`?
- [ ] Response schema KHÔNG chứa `users.id` (Integer nội bộ)?
- [ ] Response schema KHÔNG chứa `hashed_password`?
- [ ] Error message không tiết lộ chi tiết hệ thống (stack trace, đường dẫn, SQL)?
- [ ] Login/register: lỗi xác thực dùng thông báo chung (không phân biệt "email không tồn tại" vs "sai mật khẩu")?

### 3. Input Validation
- [ ] File upload: kiểm tra **magic bytes** (không chỉ Content-Type)?
- [ ] File upload: giới hạn size (50MB)?
- [ ] Pydantic schema validate tất cả input?
- [ ] UUID path param: FastAPI tự validate format?

### 4. Path Traversal
- [ ] `LocalFileStorage._resolve()` kiểm tra kết quả nằm trong `root`?
- [ ] `storage_path` từ DB không được trust mù quáng?
- [ ] Filename từ client được sanitize trước khi dùng?

### 5. Authentication & Authorization
- [ ] Mọi endpoint (trừ health/login/register) yêu cầu `CurrentUser` dependency?
- [ ] JWT phân biệt `type: "access"` vs `type: "refresh"`?
- [ ] Access token TTL ngắn (30 phút)?
- [ ] Refresh endpoint kiểm tra user vẫn active trước khi cấp token mới?

### 6. Timing Attack
- [ ] `authenticate()` chạy `verify_password()` kể cả khi email không tồn tại?
- [ ] IDOR check trả cùng response time bất kể file tồn tại hay không?

### 7. Giấy phép AGPL
- [ ] KHÔNG `import` PyMuPDF (`fitz`), `pdf2docx`?
- [ ] Ghostscript, LibreOffice chỉ gọi qua `subprocess`?
- [ ] Dependencies trong `pyproject.toml` không kéo transitive AGPL?

### 8. Subprocess Safety
- [ ] Dùng `create_subprocess_exec` (không phải `shell=True`)?
- [ ] Có `timeout` (mặc định 60s)?
- [ ] Quá timeout → kill process + job `failed`?
- [ ] Input filename không chứa injection character?

### 9. CORS & Headers
- [ ] `CORS_ORIGINS` không dùng `*` ở production?
- [ ] `Content-Disposition` sanitize filename (loại CR/LF/dấu ngoặc kép)?

### 10. Data Lifecycle
- [ ] File tạm tự xóa sau 24h (cleanup cron)?
- [ ] Quota check trước khi save-permanent?
- [ ] Soft delete: file đã xóa không đếm vào quota?

## Cách thực hiện review

```bash
# 1. Tìm endpoint không có CurrentUser
rg "async def " app/routers/ --type py | grep -v "current_user"

# 2. Tìm storage_path trong schema
rg "storage_path|thumbnail_path" app/schemas/ --type py

# 3. Tìm import AGPL
rg "import fitz|from fitz|import pdf2docx|from pdf2docx" app/ --type py

# 4. Tìm shell=True
rg "shell=True" app/ --type py

# 5. Tìm subprocess không có timeout
rg "create_subprocess|subprocess.run|subprocess.Popen" app/ --type py

# 6. Kiểm tra CORS
rg "CORS|cors" app/core/config.py app/main.py --type py
```
