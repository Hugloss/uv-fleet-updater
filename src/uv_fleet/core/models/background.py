from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from uv_fleet.core.errors import ErrorKind, FleetDomainError
from uv_fleet.core.time import utc_now
from uv_fleet.core.vocabulary import BackgroundFailureStage


class BackgroundFailure(BaseModel):
    """Typed process-local failure record for managed background workers."""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1)
    kind: ErrorKind
    retryable: bool = False
    stage: BackgroundFailureStage
    message: str = Field(min_length=1)
    observed_at: str = Field(default_factory=lambda: utc_now().isoformat())

    @classmethod
    def from_exception(cls, exc: BaseException, *, stage: BackgroundFailureStage) -> "BackgroundFailure":
        if isinstance(exc, FleetDomainError):
            return cls(
                code=exc.code,
                kind=exc.kind,
                retryable=exc.retryable,
                stage=stage,
                message=str(exc) or exc.__class__.__name__,
            )
        return cls(
            code="UNEXPECTED_BACKGROUND_FAILURE",
            kind=ErrorKind.INTERNAL,
            retryable=False,
            stage=stage,
            message=str(exc) or exc.__class__.__name__,
        )
