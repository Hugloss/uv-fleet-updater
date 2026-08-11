from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from uv_fleet.core.models.operation import OperationExecution
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.vocabulary import OperationAction

if TYPE_CHECKING:
    from uv_fleet.core.capability_model import CapabilityDefinition


@dataclass(frozen=True, slots=True)
class CapabilityExecutionRequest:
    repository: Path
    action: OperationAction
    fleet_run_id: str | None
    operation_id: str | None
    target: OperationTarget | None
    cancel_requested: Callable[[], bool] | None


class CapabilityAdapter(Protocol):
    """Typed execution port for one resolved capability."""

    def execute(self, request: CapabilityExecutionRequest) -> OperationExecution: ...


class CapabilityAdapterResolver(Protocol):
    """Resolve execution infrastructure without exposing runner-family details to the executor."""

    def resolve(self, capability: "CapabilityDefinition") -> CapabilityAdapter: ...
