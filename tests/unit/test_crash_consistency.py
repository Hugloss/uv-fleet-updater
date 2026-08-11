from __future__ import annotations

from pathlib import Path

import pytest

from tests.factories.repository_state import baseline_for
from tests.factories.operation_reports import make_operation_report
from uv_fleet.core.errors import InvalidRunTransition, JournalConflict
from uv_fleet.core.identity import repository_attempt_operation_id
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.vocabulary import FleetRunEventType, FleetRunStatus, FleetRunTerminalIntent, OperationAction
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.execution import ExecutionCoordinator
from uv_fleet.runtime.journal import Journal
from uv_fleet.services.run_recovery import FleetRunRecovery


def _recovery(journal: Journal, database: LocalDatabase) -> FleetRunRecovery:
    return FleetRunRecovery(journal, ExecutionCoordinator.for_database(database))


def _report(identity: RepositoryIdentity, run_id: str, operation_id: str):
    return make_operation_report(
        identity,
        OperationAction.INIT,
        fleet_run_id=run_id,
        operation_id=operation_id,
    )


def test_repository_attempt_claim_has_stable_operation_identity(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "attempt-id.db")
    journal = Journal(database)
    identity = RepositoryIdentity(name="api", path=tmp_path / "api")
    journal.admit_run("fleet-attempt", OperationAction.INIT, [identity])
    journal.start_run("fleet-attempt")

    operation_id = journal.claim_repository("fleet-attempt", identity.repository_id, baseline=baseline_for(identity))
    event = journal.run_events("fleet-attempt").events[-1]

    assert operation_id == repository_attempt_operation_id("fleet-attempt", identity.repository_id)
    assert event.event_type is FleetRunEventType.REPOSITORY_CLAIMED
    assert event.repository_id == identity.repository_id
    assert event.operation_id == operation_id


def test_repository_completion_must_match_pre_effect_attempt_identity(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "attempt-mismatch.db")
    journal = Journal(database)
    identity = RepositoryIdentity(name="api", path=tmp_path / "api")
    journal.admit_run("fleet-mismatch", OperationAction.INIT, [identity])
    journal.start_run("fleet-mismatch")
    claimed = journal.claim_repository("fleet-mismatch", identity.repository_id, baseline=baseline_for(identity))
    journal.start_repository_effect("fleet-mismatch", identity.repository_id, claimed)
    wrong = _report(identity, "fleet-mismatch", "op-wrong")

    with pytest.raises(InvalidRunTransition, match="durable claim"):
        journal.commit_operation(wrong)

    assert journal.operation("op-wrong") is None
    assert journal.operation(claimed) is None


def test_identical_operation_commit_is_idempotent_but_identity_rebind_is_rejected(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "commit-idempotency.db")
    journal = Journal(database)
    identity = RepositoryIdentity(name="api", path=tmp_path / "api")
    journal.admit_run("fleet-idempotent", OperationAction.INIT, [identity])
    journal.start_run("fleet-idempotent")
    operation_id = journal.claim_repository("fleet-idempotent", identity.repository_id, baseline=baseline_for(identity))
    journal.start_repository_effect("fleet-idempotent", identity.repository_id, operation_id)
    report = _report(identity, "fleet-idempotent", operation_id)

    journal.commit_operation(report)
    revision = journal.read_view().revision
    journal.commit_operation(report)

    assert journal.read_view().revision == revision
    assert len(journal.read_view().run_detail("fleet-idempotent").operations) == 1  # type: ignore[union-attr]

    # Rebinding the same attempt identity to different canonical report content is forbidden.
    changed = report.model_copy(update={"reason_code": report.reason_code.__class__.NO_UPDATES})
    with pytest.raises(JournalConflict, match="another report"):
        journal.commit_operation(changed)


def test_restart_with_read_only_open_attempt_is_confirmed_safe_to_retry(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "unknown-effect.db")
    journal = Journal(database)
    repository = tmp_path / "api"
    repository.mkdir()
    identity = RepositoryIdentity(name="api", path=repository)
    journal.admit_run("fleet-unknown", OperationAction.INIT, [identity])
    journal.start_run("fleet-unknown")
    operation_id = journal.claim_repository("fleet-unknown", identity.repository_id, baseline=baseline_for(identity))
    journal.start_repository_effect("fleet-unknown", identity.repository_id, operation_id)
    (repository / "pyproject.toml").write_text("[project]\nname='changed'\n", encoding="utf-8")

    _recovery(journal, database).recover()
    detail = journal.read_view().run_detail("fleet-unknown")

    assert detail is not None
    assert detail.run.status is FleetRunStatus.FAILED
    assert detail.run.failure is not None
    assert detail.run.failure.code == "REPOSITORY_EFFECT_CONFIRMED_NOT_APPLIED"
    assert detail.run.failure.retryable is True
    assert [(item.repository_id, item.operation_id) for item in detail.run.failure.attempts] == [
        (identity.repository_id, operation_id)
    ]
    assert detail.run.failure.attempts[0].reconciliation is not None
    assert detail.run.failure.attempts[0].reconciliation.retry_safe is True


def test_restart_completes_run_when_all_repository_results_are_already_durable(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "durable-complete.db")
    journal = Journal(database)
    identity = RepositoryIdentity(name="api", path=tmp_path / "api")
    journal.admit_run("fleet-complete-recovery", OperationAction.INIT, [identity])
    journal.start_run("fleet-complete-recovery")
    operation_id = journal.claim_repository("fleet-complete-recovery", identity.repository_id, baseline=baseline_for(identity))
    journal.start_repository_effect("fleet-complete-recovery", identity.repository_id, operation_id)
    journal.commit_operation(_report(identity, "fleet-complete-recovery", operation_id))

    _recovery(journal, database).recover()
    detail = journal.read_view().run_detail("fleet-complete-recovery")

    assert detail is not None
    assert detail.run.status is FleetRunStatus.COMPLETED
    assert detail.run.failure is None
    assert detail.run.progress.completed == 1


def test_restart_with_partial_durable_results_blocks_whole_run_replay(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "partial-recovery.db")
    journal = Journal(database)
    first = RepositoryIdentity(name="first", path=tmp_path / "first")
    second = RepositoryIdentity(name="second", path=tmp_path / "second")
    journal.admit_run("fleet-partial", OperationAction.INIT, [first, second])
    journal.start_run("fleet-partial")
    operation_id = journal.claim_repository("fleet-partial", first.repository_id, baseline=baseline_for(first))
    journal.start_repository_effect("fleet-partial", first.repository_id, operation_id)
    journal.commit_operation(_report(first, "fleet-partial", operation_id))

    _recovery(journal, database).recover()
    detail = journal.read_view().run_detail("fleet-partial")

    assert detail is not None
    assert detail.run.status is FleetRunStatus.FAILED
    assert detail.run.failure is not None
    assert detail.run.failure.code == "RUN_PARTIALLY_COMMITTED_BY_RESTART"
    assert detail.run.failure.retryable is False
    assert detail.run.progress.completed == 1


def test_restart_before_any_repository_claim_is_retryable(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "safe-retry.db")
    journal = Journal(database)
    identity = RepositoryIdentity(name="api", path=tmp_path / "api")
    journal.admit_run("fleet-safe-retry", OperationAction.INIT, [identity])
    journal.start_run("fleet-safe-retry")

    _recovery(journal, database).recover()
    detail = journal.read_view().run_detail("fleet-safe-retry")

    assert detail is not None
    assert detail.run.status is FleetRunStatus.FAILED
    assert detail.run.failure is not None
    assert detail.run.failure.code == "RUN_INTERRUPTED_BY_RESTART"
    assert detail.run.failure.retryable is True


def test_cancelled_recovery_stays_cancelled_not_failed(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "cancel-recovery-98.db")
    journal = Journal(database)
    identity = RepositoryIdentity(name="api", path=tmp_path / "api")
    journal.admit_run("fleet-cancel-recovery", OperationAction.INIT, [identity])
    journal.start_run("fleet-cancel-recovery")
    with database.transaction(write=True) as connection:
        journal.request_cancel_in(connection, "fleet-cancel-recovery")

    _recovery(journal, database).recover()
    detail = journal.read_view().run_detail("fleet-cancel-recovery")

    assert detail is not None
    assert detail.run.status is FleetRunStatus.CANCELLED
    assert detail.run.failure is None


def test_fleet_target_execution_passes_durable_attempt_identity_to_executor(tmp_path: Path) -> None:
    from uv_fleet.core.models.repository import RepositoryCatalogEntry
    from uv_fleet.core.vocabulary import FleetScope
    from uv_fleet.core.capability_registry import resolve_capability_intent
    from uv_fleet.services.fleet_target_execution import FleetTargetExecution

    database = LocalDatabase(tmp_path / "attempt-forwarding.db")
    journal = Journal(database)
    execution = ExecutionCoordinator.for_database(database)
    identity = RepositoryIdentity(name="api", path=tmp_path / "api")
    entry = RepositoryCatalogEntry(repository=identity, scope=FleetScope.INCLUDED)
    journal.admit_run("fleet-forward", OperationAction.INIT, [identity])
    journal.start_run("fleet-forward")
    ticket = execution.reserve_fleet_with("fleet-forward", expected_durable_revision=database.durable_revision(), mutate=lambda _connection: None)[0]
    captured: list[str] = []

    class CapturingExecutor:
        def run_fleet(self, repository, intent, *, fleet_run_id, operation_id, session, cancel_requested):
            del repository, intent, fleet_run_id, session, cancel_requested
            captured.append(operation_id)

    with execution.activate(ticket) as session:
        FleetTargetExecution(CapturingExecutor(), journal).execute(  # type: ignore[arg-type]
            "fleet-forward",
            resolve_capability_intent(OperationAction.INIT),
            [entry],
            session,
            parallel_safe=False,
        )

    assert captured == [repository_attempt_operation_id("fleet-forward", identity.repository_id)]
