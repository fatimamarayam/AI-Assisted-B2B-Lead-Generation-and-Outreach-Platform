"""One error shape for the whole API (SDD 6.1)."""
from fastapi import Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    def __init__(self, status: int, code: str, message: str, hint: str | None = None):
        self.status, self.code, self.message, self.hint = status, code, message, hint


async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status,
        content={"error": {"code": exc.code, "message": exc.message, "hint": exc.hint}},
    )


def not_found(what: str) -> AppError:
    return AppError(404, f"{what.upper()}_NOT_FOUND", f"{what.capitalize()} not found.")
