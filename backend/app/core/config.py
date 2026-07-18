"""Application configuration.

Nạp cấu hình qua biến môi trường / file `.env` (pydantic-settings). Không hardcode
bí mật trong code — xem `.env.example` để biết các khóa cần thiết.
"""

from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_INSECURE_SECRET = "dev-insecure-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Ứng dụng ---
    PROJECT_NAME: str = "RyanPDF"
    ENVIRONMENT: Literal["development", "staging", "production"] = "development"
    API_V1_PREFIX: str = "/api/v1"
    DEBUG: bool = False

    # --- Cơ sở dữ liệu (async SQLAlchemy + asyncpg) ---
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "ryanpdf"
    POSTGRES_PASSWORD: str = "ryanpdf"
    POSTGRES_DB: str = "ryanpdf"

    # --- Bảo mật / JWT ---
    JWT_SECRET_KEY: str = _DEV_INSECURE_SECRET
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # --- CORS (danh sách origin, phân tách bằng dấu phẩy) ---
    CORS_ORIGINS: str = "http://localhost:5173"

    # --- Lưu trữ file (LocalFileStorage) ---
    # Đường dẫn tương đối: local dev chạy uvicorn từ `backend/` -> resolve thành
    # `backend/storage/`; trong container WORKDIR=/srv -> resolve thành
    # `/srv/storage` (đúng volume mount ở docker-compose.yml), không cần override.
    STORAGE_ROOT: str = "storage"

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def database_url(self) -> str:
        """DSN async cho SQLAlchemy (driver asyncpg)."""
        return (
            f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT == "production"

    @model_validator(mode="after")
    def _enforce_production_secrets(self) -> "Settings":
        """Chặn khởi động production nếu còn dùng secret mặc định (dev)."""
        if self.is_production and self.JWT_SECRET_KEY == _DEV_INSECURE_SECRET:
            raise ValueError(
                "JWT_SECRET_KEY phải được đặt (khác giá trị dev) khi ENVIRONMENT=production."
            )
        return self


@lru_cache
def get_settings() -> Settings:
    """Trả về Settings singleton (cache) để tránh đọc .env nhiều lần."""
    return Settings()


settings = get_settings()
