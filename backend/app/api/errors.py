"""Turns refusals into the contract's error body: `{"detail": "One sentence."}` (§1).

The business rules raise domain errors without knowing about HTTP; this is the one
place that maps them to status codes, as the Stage 1 sequence diagrams specify.
"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic_core import ErrorDetails

from app.domain.errors import Conflict, DomainError, Gone, NotAllowed, RuleViolation

STATUS_FOR: tuple[tuple[type[DomainError], int], ...] = (
    (NotAllowed, 403),
    (Conflict, 409),
    (Gone, 410),
    (RuleViolation, 422),
)


def status_for(error: DomainError) -> int:
    return next((code for kind, code in STATUS_FOR if isinstance(error, kind)), 422)


def validation_sentence(errors: list[ErrorDetails]) -> str:
    """FastAPI sends a list of errors; the contract wants one sentence (the first one)."""
    if not errors:
        return "The request is not valid."
    first = errors[0]
    names = [part for part in first["loc"] if isinstance(part, str)]
    field = names[-1] if names and names[-1] not in {"body", "query", "path", "form"} else None
    if first["type"] == "missing":
        return f"{field} is required." if field else "Something is missing from the request."
    message = first["msg"].rstrip(".")
    return f"{field}: {message}." if field else f"{message}."


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def domain_error(_: Request, error: DomainError) -> JSONResponse:
        return JSONResponse({"detail": error.message}, status_code=status_for(error))

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, error: RequestValidationError) -> JSONResponse:
        return JSONResponse({"detail": validation_sentence(list(error.errors()))}, status_code=422)
