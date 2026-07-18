"""Error contract thống nhất — mục 9 của plan.

Mọi lỗi nghiệp vụ ném một `AppError` (hoặc lớp con). Handler ở `main.py` chuyển
thành JSON `{code, message, detail}` với đúng HTTP status.
"""

from typing import Any


class AppError(Exception):
    """Lỗi ứng dụng ánh xạ sang error contract chuẩn."""

    code: str = "INTERNAL_ERROR"
    status_code: int = 500
    message: str = "Đã có lỗi xảy ra."

    def __init__(
        self, message: str | None = None, detail: dict[str, Any] | None = None
    ) -> None:
        self.message = message or self.message
        self.detail = detail or {}
        super().__init__(self.message)


class InvalidInputError(AppError):
    code = "INVALID_INPUT"
    status_code = 422
    message = "Dữ liệu không hợp lệ."


class UnauthorizedError(AppError):
    code = "UNAUTHORIZED"
    status_code = 401
    message = "Chưa xác thực."


class ForbiddenError(AppError):
    code = "FORBIDDEN"
    status_code = 403
    message = "Quyền truy cập bị từ chối."


class NotFoundError(AppError):
    code = "NOT_FOUND"
    status_code = 404
    message = "Không tìm thấy tài nguyên."


class FileTooLargeError(AppError):
    code = "FILE_TOO_LARGE"
    status_code = 413
    message = "Tệp vượt quá dung lượng cho phép."


class UnsupportedMediaError(AppError):
    code = "UNSUPPORTED_MEDIA"
    status_code = 415
    message = "Định dạng tệp không được hỗ trợ."


class QuotaExceededError(AppError):
    code = "QUOTA_EXCEEDED"
    status_code = 409
    message = "Vượt quá dung lượng lưu trữ."


class EmailAlreadyExistsError(AppError):
    code = "EMAIL_EXISTS"
    status_code = 409
    message = "Email đã được đăng ký."


class RateLimitedError(AppError):
    code = "RATE_LIMITED"
    status_code = 429
    message = "Quá nhiều yêu cầu, vui lòng thử lại sau."


class JobFailedError(AppError):
    code = "JOB_FAILED"
    status_code = 500
    message = "Xử lý tác vụ thất bại."
