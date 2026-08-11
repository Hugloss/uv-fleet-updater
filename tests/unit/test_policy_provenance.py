from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.factories.operation_reports import make_operation_report
from tests.factories.policy import make_policy_snapshot
from uv_fleet.core.vocabulary import OperationAction, PolicySource
from uv_fleet.core.models.policy import PolicySnapshot
from uv_fleet.core.models.provenance import OperationProvenance


def test_policy_snapshot_id_is_deterministic() -> None:
    first = make_policy_snapshot()
    second = make_policy_snapshot()
    assert first.policy_id == second.policy_id


def test_policy_snapshot_rejects_noncanonical_id() -> None:
    valid = make_policy_snapshot()
    with pytest.raises(ValidationError):
        PolicySnapshot(
            policy_id="policy-wrong",
            captured_at=valid.captured_at,
            values=valid.values,
            sources=valid.sources,
        )


def test_policy_sources_capture_resolution_precedence() -> None:
    snapshot = make_policy_snapshot()
    assert snapshot.sources.resolution is PolicySource.BUILTIN_DEFAULT
    assert snapshot.sources.workspace_scope is PolicySource.DERIVED
    assert snapshot.sources.uv_required_version is PolicySource.ABSENT


def test_operation_report_binds_policy_to_provenance(tmp_path: Path) -> None:
    report = make_operation_report(tmp_path / "repo", OperationAction.UPDATE)
    policy = make_policy_snapshot()
    report.policy = policy
    report.provenance = OperationProvenance(
        operation_id=report.provenance.operation_id,
        fleet_run_id=report.provenance.fleet_run_id,
        started_at=policy.captured_at,
        finished_at=policy.captured_at,
        repository_id=report.repository.repository_id,
        policy_id=policy.policy_id,
    )
    validated = type(report).model_validate(report.model_dump(mode="json"))
    assert validated.provenance.policy_id == validated.policy.policy_id  # type: ignore[union-attr]


def test_operation_report_rejects_mismatched_policy_id(tmp_path: Path) -> None:
    report = make_operation_report(tmp_path / "repo", OperationAction.UPDATE)
    policy = make_policy_snapshot()
    payload = report.model_dump(mode="json")
    payload["policy"] = policy.model_dump(mode="json")
    payload["provenance"]["policy_id"] = "policy-wrong"
    payload["provenance"]["started_at"] = policy.captured_at.isoformat()
    payload["provenance"]["finished_at"] = policy.captured_at.isoformat()
    with pytest.raises(ValidationError):
        type(report).model_validate(payload)
