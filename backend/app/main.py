"""Điểm khởi tạo ứng dụng FastAPI.

- Đăng ký CORS theo whitelist (không dùng `*` ở production).
- Đăng ký exception handler để mọi lỗi tuân theo error contract `{code, message, detail}`.
- Include router. Router API v1 (auth/files/jobs) sẽ được thêm ở phase sau.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import __version__
from app.core.config import settings
from app.core.exceptions import AppError
from app.routers import auth, files, health
from app.schemas.common import ErrorResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup/shutdown hook (vd: reconcile job mồ côi — mục 4) sẽ thêm ở phase sau.
    yield


def _register_exception_handlers(app: FastAPI) -> None:
    def _json_error(status_code: int, code: str, message: str, detail: dict) -> JSONResponse:
        payload = ErrorResponse(code=code, message=message, detail=detail)
        return JSONResponse(status_code=status_code, content=jsonable_encoder(payload))

    @app.exception_handler(AppError)
    async def _app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        return _json_error(exc.status_code, exc.code, exc.message, exc.detail)

    @app.exception_handler(RequestValidationError)
    async def _validation_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return _json_error(
            422, "INVALID_INPUT", "Dữ liệu không hợp lệ.", {"errors": exc.errors()}
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code_map = {
            401: "UNAUTHORIZED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            413: "FILE_TOO_LARGE",
            415: "UNSUPPORTED_MEDIA",
            429: "RATE_LIMITED",
        }
        return _json_error(
            exc.status_code,
            code_map.get(exc.status_code, "HTTP_ERROR"),
            str(exc.detail),
            {},
        )


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.PROJECT_NAME,
        version=__version__,
        openapi_url=f"{settings.API_V1_PREFIX}/openapi.json",
        docs_url="/docs",
        redoc_url=None,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    _register_exception_handlers(app)

    app.include_router(health.router)
    app.include_router(auth.router, prefix=settings.API_V1_PREFIX)
    app.include_router(files.router, prefix=settings.API_V1_PREFIX)
    # app.include_router(jobs.router, prefix=settings.API_V1_PREFIX)  # phase sau

    return app


app = create_app()
