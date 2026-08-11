from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.factories.operation_reports import make_operation_report
from uv_fleet.core.vocabulary import (
    FleetScope,
    OperationAction,
    ReadinessState,
    ResultFreshness,
    Verdict,
    FleetRunStatus,
)
from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.fleet import FleetRepository, FleetSnapshot, OperationState
from uv_fleet.core.models.repository import RepositoryCatalogEntry, RepositoryIdentity
from uv_fleet.core.models.run import FleetRunDetail, FleetRunProgress, FleetRunState
from uv_fleet.core.time import utc_now
from uv_fleet.core.projections import (
    build_fleet_repository,
    build_fleet_snapshot,
    FleetProjectionContext,
    build_fleet_summary,
    build_operation_state,
    explain_guidance,
    explain_operation,
)


def entry(path: Path) -> RepositoryCatalogEntry:
    identity = RepositoryIdentity(name=path.name, path=path)
    return RepositoryCatalogEntry(repository=identity, scope=FleetScope.INCLUDED)



def run_detail(report, fleet_run_id: str) -> FleetRunDetail:
    now = utc_now()
    attention = report.repository_verdict.needs_attention
    failed = report.repository_verdict is Verdict.FAILED
    state = FleetRunState(
        fleet_run_id=fleet_run_id,
        action=report.action,
        status=FleetRunStatus.COMPLETED,
        targets=[report.repository],
        accepted_at=now,
        started_at=now,
        finished_at=now,
        progress=FleetRunProgress(
            total=1,
            completed=1,
            succeeded=0 if attention else 1,
            failed=1 if failed else 0,
            needs_attention=1 if attention else 0,
        ),
    )
    return FleetRunDetail(run=state, operations=[report])


def test_operation_state_builder_is_the_semantic_explanation_owner(tmp_path: Path) -> None:
    repository = tmp_path / "repo"
    repository.mkdir()
    report = make_operation_report(repository, OperationAction.INIT)
    other = make_operation_report(
        repository,
        OperationAction.UPDATE,
        Verdict.FAILED,
        ReasonCode.TESTS_FAILED,
    )
    synthetic = OperationState(
        report=report,
        freshness=ResultFreshness.CURRENT,
        explanation=explain_operation(other),
    )

    canonical = build_operation_state(report, ResultFreshness.CURRENT)

    assert synthetic.explanation != canonical.explanation
    assert canonical.explanation == explain_operation(report)


def test_repository_rejects_operation_in_wrong_action_slot(tmp_path: Path) -> None:
    catalog = entry(tmp_path / "repo")
    catalog.repository.path.mkdir()
    report = make_operation_report(catalog.repository, OperationAction.INIT)
    state = build_operation_state(report, ResultFreshness.CURRENT)

    with pytest.raises(ValidationError, match="plan slot requires a plan report"):
        FleetRepository(
            repository=catalog.repository,
            scope=FleetScope.INCLUDED,
            readiness_state=ReadinessState.NOT_CHECKED,
            guidance=explain_guidance(FleetScope.INCLUDED, ReadinessState.NOT_CHECKED, None),
            plan=state,
        )


def test_repository_builder_is_the_readiness_projection_owner(tmp_path: Path) -> None:
    catalog = entry(tmp_path / "repo")
    catalog.repository.path.mkdir()
    init = build_operation_state(
        make_operation_report(catalog.repository, OperationAction.INIT),
        ResultFreshness.CURRENT,
    )
    valid = build_fleet_repository(catalog, init=init)
    synthetic = FleetRepository(
        **{
            **valid.model_dump(),
            "readiness_state": ReadinessState.STALE,
        }
    )

    rebuilt = build_fleet_repository(catalog, init=init)

    assert synthetic.readiness_state is ReadinessState.STALE
    assert rebuilt.readiness_state is valid.readiness_state


def test_summary_attention_is_repository_union_not_max_of_independent_counts(
    tmp_path: Path,
) -> None:
    first_entry = entry(tmp_path / "first")
    second_entry = entry(tmp_path / "second")
    first_entry.repository.path.mkdir()
    second_entry.repository.path.mkdir()

    first_init = build_operation_state(
        make_operation_report(
            first_entry.repository,
            OperationAction.INIT,
            Verdict.MANUAL_ACTION_REQUIRED,
            ReasonCode.DIRTY_WORKTREE,
        ),
        ResultFreshness.CURRENT,
    )
    second_init = build_operation_state(
        make_operation_report(second_entry.repository, OperationAction.INIT),
        ResultFreshness.CURRENT,
    )
    second_update = build_operation_state(
        make_operation_report(
            second_entry.repository,
            OperationAction.UPDATE,
            Verdict.FAILED,
            ReasonCode.TESTS_FAILED,
            fleet_run_id="fleet-update",
        ),
        ResultFreshness.CURRENT,
    )
    repositories = [
        build_fleet_repository(first_entry, init=first_init),
        build_fleet_repository(second_entry, init=second_init, update=second_update),
    ]

    summary = build_fleet_summary(FleetProjectionContext.build(repositories, None, [run_detail(second_update.report, "fleet-update")]))

    assert summary.needs_attention == 2
    assert summary.failed == 1


def test_summary_does_not_treat_direct_update_as_fleet_run_result(tmp_path: Path) -> None:
    catalog = entry(tmp_path / "repo")
    catalog.repository.path.mkdir()
    init = build_operation_state(
        make_operation_report(catalog.repository, OperationAction.INIT),
        ResultFreshness.CURRENT,
    )
    direct_update = build_operation_state(
        make_operation_report(
            catalog.repository,
            OperationAction.UPDATE,
            Verdict.UPDATED,
            ReasonCode.DEPENDENCIES_UPDATED,
            fleet_run_id=None,
        ),
        ResultFreshness.CURRENT,
    )
    repository = build_fleet_repository(catalog, init=init, update=direct_update)

    summary = build_fleet_summary(FleetProjectionContext.build([repository], None, []))

    assert summary.updated == 0
    assert summary.unchanged == 0
    assert summary.failed == 0


def test_snapshot_builder_is_the_summary_and_source_manifest_owner(tmp_path: Path) -> None:
    catalog = entry(tmp_path / "repo")
    catalog.repository.path.mkdir()
    init = build_operation_state(
        make_operation_report(catalog.repository, OperationAction.INIT),
        ResultFreshness.CURRENT,
    )
    repository = build_fleet_repository(catalog, init=init)
    snapshot = build_fleet_snapshot(
        [repository],
        durable_revision=1,
        journal_revision=1,
        active_fleet_run=None,
        latest_fleet_runs=[],
    )

    synthetic = FleetSnapshot(
        provenance=snapshot.provenance.model_copy(update={"source_operations": []}),
        summary=snapshot.summary.model_copy(update={"ready_for_update": 99}),
        attention=snapshot.attention,
        repositories=snapshot.repositories,
    )
    rebuilt = build_fleet_snapshot(
        [repository],
        durable_revision=1,
        journal_revision=1,
        active_fleet_run=None,
        latest_fleet_runs=[],
    )

    assert synthetic.summary != rebuilt.summary
    assert synthetic.provenance.source_operations != rebuilt.provenance.source_operations
    assert rebuilt.provenance.snapshot_id == snapshot.provenance.snapshot_id
    assert rebuilt.provenance.source_operations == snapshot.provenance.source_operations
    assert rebuilt.summary == snapshot.summary
    assert rebuilt.attention == snapshot.attention
    assert rebuilt.repositories == snapshot.repositories
