"""Erros da API, sempre devolvidos como {"code": ..., "message": ...} (schemas.ErrorResponse)."""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.schemas import ErrorCode


class ApiError(Exception):
    status_code = 400
    code = ErrorCode.UNKNOWN

    def __init__(self, message: str):
        self.message = message


class ValidationFailed(ApiError):
    status_code, code = 422, ErrorCode.VALIDATION


class Unauthenticated(ApiError):
    status_code, code = 401, ErrorCode.UNAUTHENTICATED


class Forbidden(ApiError):
    status_code, code = 403, ErrorCode.FORBIDDEN


class NotFound(ApiError):
    status_code, code = 404, ErrorCode.NOT_FOUND


class Duplicate(ApiError):
    status_code, code = 409, ErrorCode.DUPLICATE


class StorageUnavailable(ApiError):
    status_code, code = 502, ErrorCode.UNKNOWN


def _body(code: ErrorCode, message: str) -> dict:
    return {"code": code.value, "message": message}


_HTTP_CODES = {401: ErrorCode.UNAUTHENTICATED, 403: ErrorCode.FORBIDDEN, 404: ErrorCode.NOT_FOUND}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def api_error(_: Request, exc: ApiError):
        headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None
        return JSONResponse(_body(exc.code, exc.message), status_code=exc.status_code, headers=headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        first = exc.errors()[0] if exc.errors() else {}
        field = ".".join(str(p) for p in first.get("loc", []) if p not in ("body", "query", "path"))
        message = f"Campo inválido: {field} ({first.get('msg', '')})" if field else "Requisição inválida."
        return JSONResponse(_body(ErrorCode.VALIDATION, message), status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, exc: StarletteHTTPException):
        code = _HTTP_CODES.get(exc.status_code, ErrorCode.UNKNOWN)
        return JSONResponse(_body(code, str(exc.detail)), status_code=exc.status_code)
