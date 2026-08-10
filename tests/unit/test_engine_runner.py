from pathlib import Path

import pytest

from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.operation import OperationExecution, OperationReport
from uv_fleet.core.models.provenance import create_operation_provenance
from uv_fleet.core.vocabulary import ExecutionStatus, OperationAction, Verdict
from uv_fleet.engine.runner import EngineRunner


def _execution(context) -> OperationExecution:
    report = OperationReport(
        action=context.action,
        target=context.target,
        provenance=create_operation_provenance(context.identity, fleet_run_id=context.fleet_run_id),
        repository=context.identity,
        execution_status=ExecutionStatus.COMPLETED,
        repository_verdict=Verdict.READY,
        reason_code=ReasonCode.READY,
    )
    return OperationExecution(returncode=0, stdout="ok", stderr="", report=report)


def test_engine_runner_dispatches_native_operation_with_canonical_context(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repository = tmp_path / "repo"
    repository.mkdir()
    observed = {}

    def fake_run(context):
        observed["context"] = context
        return _execution(context)

    monkeypatch.setattr("uv_fleet.engine.runner.init.run", fake_run)
    execution = EngineRunner(timeout_seconds=5).run(
        repository,
        OperationAction.INIT,
        fleet_run_id="fleet-test",
    )

    context = observed["context"]
    assert context.repository == repository.resolve()
    assert context.fleet_run_id == "fleet-test"
    assert execution.report.reason_code is ReasonCode.READY
    assert execution.report.provenance.fleet_run_id == "fleet-test"


def test_engine_runner_rejects_non_engine_capability(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="does not implement"):
        EngineRunner().run(tmp_path, OperationAction.RECIPE)
