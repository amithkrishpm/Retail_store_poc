"""RFC 7807-style problem+json errors."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class AppError(Exception):
    def __init__(
        self,
        status: int,
        code: str,
        detail: str,
        *,
        title: str | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        self.status = status
        self.code = code
        self.detail = detail
        self.title = title or code.replace("_", " ").lower().title()
        self.extra = extra or {}
        super().__init__(detail)


def problem_body(
    code: str,
    title: str,
    detail: str,
    request_id: str,
    *,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "code": code,
        "title": title,
        "detail": detail,
        "request_id": request_id,
    }
    if extra:
        body["extra"] = extra
    return body


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError) -> JSONResponse:
        rid = getattr(request.state, "request_id", "-")
        return JSONResponse(
            status_code=exc.status,
            content=problem_body(exc.code, exc.title, exc.detail, rid, extra=exc.extra or None),
            media_type="application/problem+json",
            headers={"X-Request-ID": rid},
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        rid = getattr(request.state, "request_id", "-")
        code = f"HTTP_{exc.status_code}"
        return JSONResponse(
            status_code=exc.status_code,
            content=problem_body(code, code, str(exc.detail), rid),
            media_type="application/problem+json",
            headers={"X-Request-ID": rid},
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        rid = getattr(request.state, "request_id", "-")
        return JSONResponse(
            status_code=422,
            content=problem_body(
                "VALIDATION_FAILED",
                "Validation failed",
                "; ".join(f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}" for e in exc.errors()),
                rid,
            ),
            media_type="application/problem+json",
            headers={"X-Request-ID": rid},
        )