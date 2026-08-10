from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from uv_fleet.core.models.enums import OperationAction
from uv_fleet.core.models.operation import OperationExecution
from uv_fleet.core.models.target import OperationTarget


class OperationCancelledError(RuntimeError):
    pass


class OperationRunner(Protocol):
    def run(
        self,
        repository: Path,
        action: OperationAction,
        *,
        fleet_run_id: str | None = None,
        target: OperationTarget | None = None,
        cancel_requested: Callable[[], bool] | None = None,
    ) -> OperationExecution: ...
