from __future__ import annotations

from pathlib import Path

from uv_fleet.core.capability_model import CapabilityRunnerKind
from uv_fleet.core.models.capability import CapabilityTargetKind
from uv_fleet.core.vocabulary import OperationAction
from uv_fleet.services.capability_developer import (
    CapabilityScaffoldRequest,
    describe_capability,
    scaffold_capability,
)


def test_capability_show_traces_distributed_owners_without_colocation() -> None:
    report = describe_capability("dependency-update")
    assert "capability_engine_definitions.py" in report
    assert "engine/runner.py" in report
    assert "capability_adapters.py" in report
    assert "ExecutionCommitBoundary" in report


def test_capability_scaffold_generates_golden_path_packet(tmp_path: Path) -> None:
    packet = scaffold_capability(
        CapabilityScaffoldRequest(
            capability_id="hello-world",
            action=OperationAction.STATUS,
            runner_kind=CapabilityRunnerKind.ENGINE,
            label="Hello world",
            description="Demonstrate the capability golden path.",
            target_kind=CapabilityTargetKind.NONE,
        )
    )

    assert "CapabilityDefinition(" in packet.definition_snippet
    assert "CapabilityRunnerKind.ENGINE" in packet.definition_snippet
    assert "Do not add capability-specific branches to FleetService" in packet.render()
    written = packet.write(tmp_path / "scaffold")
    assert all(path.exists() for path in written)
    assert "capability_by_id" in (tmp_path / "scaffold" / "test_capability.py").read_text()
