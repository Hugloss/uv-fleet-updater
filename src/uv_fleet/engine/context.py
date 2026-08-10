from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.vocabulary import OperationAction


@dataclass(frozen=True, slots=True)
class OperationContext:
    repository: Path
    identity: RepositoryIdentity
    action: OperationAction
    operation_id: str
    fleet_run_id: str | None
    target: OperationTarget | None
    timeout_seconds: float
    cancel_requested: Callable[[], bool] | None
