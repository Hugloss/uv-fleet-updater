from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.factories.operation_reports import make_operation_report
from uv_fleet.core.identity import stable_id
from uv_fleet.core.vocabulary import (
    IndexPolicy,
    OperationAction,
    PolicySource,
    PrereleaseStrategy,
    ResolutionStrategy,
    WorkspaceMode,
    WorkspaceScope,
)
from uv_fleet.core.models.policy import PolicySnapshot, PolicySources, PolicyValues
from uv_fleet.core.models.provenance import OperationProvenance
from uv_fleet.core.time import utc_now


def policy_snapshot() -> PolicySnapshot:
    values = PolicyValues(
        remote="auto",
        default_branch="auto",
        require_remote=True,
        test_command="uv run --locked pytest",
        require_audit=False,
        fail_on_audit=True,
        audit_timeout_seconds=20,
        git_timeout_seconds=30,
        exclude_newer=None,
        malware_check=False,
        workspace_mode=WorkspaceMode.AUTO,
        workspace_scope=WorkspaceScope.ROOT_ONLY,
        resolution=ResolutionStrategy.HIGHEST,
        prerelease=PrereleaseStrategy.IF_NECESSARY_OR_EXPLICIT,
        index_policy=IndexPolicy.DEFAULT_OR_USER_CONFIG,
        uv_required_version=None,
        min_uv_version="0.10.0",
        require_python_pin=False,
    )
    sources = PolicySources(
        remote=PolicySource.FLEET_POLICY,
        default_branch=PolicySource.FLEET_POLICY,
        require_remote=PolicySource.FLEET_POLICY,
        test_command=PolicySource.FLEET_POLICY,
        require_audit=PolicySource.FLEET_POLICY,
        fail_on_audit=PolicySource.FLEET_POLICY,
        audit_timeout_seconds=PolicySource.FLEET_POLICY,
        git_timeout_seconds=PolicySource.FLEET_POLICY,
        exclude_newer=PolicySource.ABSENT,
        malware_check=PolicySource.FLEET_POLICY,
        workspace_mode=PolicySource.FLEET_POLICY,
        workspace_scope=PolicySource.DERIVED,
        resolution=PolicySource.BUILTIN_DEFAULT,
        prerelease=PolicySource.BUILTIN_DEFAULT,
        index_policy=PolicySource.AMBIENT_OR_DEFAULT,
        uv_required_version=PolicySource.ABSENT,
        min_uv_version=PolicySource.FLEET_POLICY,
        require_python_pin=PolicySource.FLEET_POLICY,
    )
    payload = {
        "values": values.model_dump(mode="json"),
        "sources": sources.model_dump(mode="json"),
    }
    return PolicySnapshot(
        policy_id=stable_id("policy", payload),
        captured_at=utc_now(),
        values=values,
        sources=sources,
    )


def test_policy_snapshot_id_is_deterministic() -> None:
    first = policy_snapshot()
    second = policy_snapshot()
    assert first.policy_id == second.policy_id


def test_policy_snapshot_rejects_noncanonical_id() -> None:
    valid = policy_snapshot()
    with pytest.raises(ValidationError):
        PolicySnapshot(
            policy_id="policy-wrong",
            captured_at=valid.captured_at,
            values=valid.values,
            sources=valid.sources,
        )


def test_policy_sources_capture_resolution_precedence() -> None:
    snapshot = policy_snapshot()
    assert snapshot.sources.resolution is PolicySource.BUILTIN_DEFAULT
    assert snapshot.sources.workspace_scope is PolicySource.DERIVED
    assert snapshot.sources.uv_required_version is PolicySource.ABSENT


def test_operation_report_binds_policy_to_provenance(tmp_path: Path) -> None:
    report = make_operation_report(tmp_path / "repo", OperationAction.UPDATE)
    policy = policy_snapshot()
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
    policy = policy_snapshot()
    payload = report.model_dump(mode="json")
    payload["policy"] = policy.model_dump(mode="json")
    payload["provenance"]["policy_id"] = "policy-wrong"
    payload["provenance"]["started_at"] = policy.captured_at.isoformat()
    payload["provenance"]["finished_at"] = policy.captured_at.isoformat()
    with pytest.raises(ValidationError):
        type(report).model_validate(payload)
