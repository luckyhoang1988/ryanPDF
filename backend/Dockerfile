# syntax=docker/dockerfile:1
# Runtime pin về 3.12-slim: mọi thư viện PDF (pikepdf/img2pdf/pdf2image) đều có
# wheel ổn định. KHÔNG dùng 3.14 (bleeding-edge) cho production.
FROM python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /srv

# Binary hệ thống cho PDF sẽ thêm dần theo phase:
#   Phase 1: ghostscript libreoffice poppler-utils
#   Phase 3: tesseract-ocr
# Hiện chỉ cần curl cho HEALTHCHECK.
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl \
    && rm -rf /var/lib/apt/lists/*

# Cài dependencies + package. Copy cả pyproject và app trước khi build vì
# hatchling cần source `app/` để đóng gói.
COPY pyproject.toml README.md ./
COPY app ./app
RUN pip install --upgrade pip && pip install .

# Cấu hình Alembic (migration chạy lúc container start — xem docker-compose).
COPY alembic.ini ./
COPY migrations ./migrations

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -fsS http://localhost:8000/health || exit 1

# MVP: 1 worker Uvicorn duy nhất (asyncio.Semaphore chỉ giới hạn concurrency
# trong 1 process — nhiều worker sẽ vô hiệu semaphore, mục 4 của plan).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
