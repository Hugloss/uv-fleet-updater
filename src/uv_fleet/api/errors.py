from __future__ import annotations

from typing import Any

from fastapi import HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from uv_fleet.api.correlation import request_id
from uv_fleet.core.errors import (
    CapabilityUnavailable,
    DatabaseSchemaMismatch,
    DurableStateBusy,
    ExecutionBusy,
    FilesystemBrowseError,
    FleetDomainError,
    InvalidRequest,
    InvalidRunTransition,
    JournalCorruption,
    JournalConflict,
    LeaseLost,
    LocationNotDirectory,
    OperationCancelled,
    OperationNotFound,
    OperationSuperseded,
    RepositoryNotManaged,
    ResourceNotFound,
    RunNotFound,
    SecurityRunNotFound,
    StateConflict,
    StateMetadataMissing,
    TargetSelectionError,
    WorkflowExecutionActive,
    WorkflowNotFound,
)


class ApiErrorResponse(BaseModel):
    code: str
    message: str
    retryable: bool = False
    details: dict[str, Any] = Field(default_factory=dict)
    request_id: str | None = None


def common_error_responses() -> dict[int | str, dict[str, object]]:
    return {
        400: {"model": ApiErrorResponse, "description": "Invalid request"},
        404: {"model": ApiErrorResponse, "description": "Resource not found"},
        409: {"model": ApiErrorResponse, "description": "Current state conflicts with the request"},
        422: {"model": ApiErrorResponse, "description": "Request validation failed"},
    }


async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    detail = exc.detail
    if isinstance(detail, dict) and "code" in detail and "message" in detail:
        payload = ApiErrorResponse.model_validate(detail)
    else:
        payload = ApiErrorResponse(
            code=_status_code(exc.status_code),
            message=str(detail),
            retryable=exc.status_code in {408, 429, 503},
        )
    payload.request_id = request_id(request)
    return JSONResponse(status_code=exc.status_code, content=payload.model_dump(mode="json"))


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    payload = ApiErrorResponse(
        code="VALIDATION_ERROR",
        message="Request validation failed",
        details={"errors": exc.errors()},
        request_id=request_id(request),
    )
    return JSONResponse(status_code=422, content=payload.model_dump(mode="json"))


async def domain_exception_handler(request: Request, exc: FleetDomainError) -> JSONResponse:
    status_code = _domain_status(exc)
    payload = ApiErrorResponse(
        code=exc.code,
        message=str(exc),
        retryable=exc.retryable,
        request_id=request_id(request),
    )
    return JSONResponse(status_code=status_code, content=payload.model_dump(mode="json"))


def _domain_status(exc: FleetDomainError) -> int:
    if isinstance(
        exc,
        (
            ResourceNotFound,
            RunNotFound,
            OperationNotFound,
            RepositoryNotManaged,
            WorkflowNotFound,
            SecurityRunNotFound,
        ),
    ):
        return 404
    if isinstance(exc, (CapabilityUnavailable, InvalidRequest, LocationNotDirectory, FilesystemBrowseError)):
        return 400
    if isinstance(
        exc,
        (
            StateConflict,
            DurableStateBusy,
            WorkflowExecutionActive,
            InvalidRunTransition,
            JournalConflict,
            ExecutionBusy,
    FilesystemBrowseError,
            LeaseLost,
            OperationCancelled,
            OperationSuperseded,
            TargetSelectionError,
        ),
    ):
        return 409
    if isinstance(exc, (JournalCorruption, DatabaseSchemaMismatch, StateMetadataMissing)):
        return 500
    return 400


def problem(code: str, message: str, *, status_code: int, retryable: bool = False) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail=ApiErrorResponse(code=code, message=message, retryable=retryable).model_dump(mode="json"),
    )


def _status_code(status_code: int) -> str:
    return {
        400: "BAD_REQUEST",
        404: "NOT_FOUND",
        409: "CONFLICT",
        422: "VALIDATION_ERROR",
        503: "SERVICE_UNAVAILABLE",
    }.get(status_code, "REQUEST_FAILED")
