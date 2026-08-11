from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from uv_fleet.core.ports.capability_adapter import CapabilityExecutionRequest


@dataclass(slots=True)
class RunnerAdapterStub:
    runner: Any

    def execute(self, request: CapabilityExecutionRequest):
        kwargs: dict[str, object] = {
            "fleet_run_id": request.fleet_run_id,
            "cancel_requested": request.cancel_requested,
        }
        if request.target is not None:
            kwargs["target"] = request.target
        result = self.runner.run(request.repository, request.action, **kwargs)
        if request.operation_id is None:
            return result
        provenance = result.report.provenance.model_copy(
            update={"operation_id": request.operation_id}
        )
        report = result.report.model_copy(update={"provenance": provenance})
        return result.model_copy(update={"report": report})


class FixedCapabilityAdapterResolver:
    def __init__(self, adapter):
        self._adapter = adapter

    def resolve(self, _capability):
        return self._adapter
