from pathlib import Path

import pytest

from tests.factories.repository_state import baseline_for

from uv_fleet.core.errors import InvalidRunTransition, RunNotFound
from uv_fleet.core.identity import repository_attempt_operation_id
from uv_fleet.core.vocabulary import (
    ExecutionStatus,
    FleetRunEventType,
    FleetRunStatus,
    FleetRunTerminalIntent,
    OperationAction,
    ResultFreshness,
    Verdict,
)
from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.operation import OperationReport
from uv_fleet.core.models.provenance import create_operation_provenance
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.journal import Journal


def operation(
    identity: RepositoryIdentity,
    action: OperationAction,
    fleet_run_id: str | None,
    operation_id: str,
    verdict: Verdict = Verdict.READY,
) -> OperationReport:
    if fleet_run_id is not None:
        operation_id = repository_attempt_operation_id(fleet_run_id, identity.repository_id)
    return OperationReport(
        action=action,
        provenance=create_operation_provenance(
            identity,
            fleet_run_id=fleet_run_id,
            operation_id=operation_id,
        ),
        repository=identity,
        execution_status=ExecutionStatus.COMPLETED,
        repository_verdict=verdict,
        reason_code=(ReasonCode.NO_UPDATES if verdict is Verdict.UNCHANGED else ReasonCode.READY),
    )



def claim_effect(journal: Journal, run_id: str, identity: RepositoryIdentity) -> str:
    operation_id = journal.claim_repository(
        run_id, identity.repository_id, baseline=baseline_for(identity)
    )
    journal.start_repository_effect(run_id, identity.repository_id, operation_id)
    return operation_id

def running_journal(tmp_path: Path, *, action: OperationAction = OperationAction.INIT) -> tuple[Journal, RepositoryIdentity]:
    journal = Journal(LocalDatabase(tmp_path / "state.db"))
    identity = RepositoryIdentity(name="api", path=tmp_path / "api")
    journal.admit_run("run-1", action, [identity])
    journal.start_run("run-1")
    claim_effect(journal, "run-1", identity)
    return journal, identity


def test_fleet_operation_commit_appends_report_and_completion_as_one_fact(tmp_path: Path) -> None:
    journal, identity = running_journal(tmp_path)
    report = operation(identity, OperationAction.INIT, "run-1", "op-1")
    operation_id = report.provenance.operation_id

    journal.commit_operation(report)
    state = journal.terminalize_run("run-1", FleetRunTerminalIntent.COMPLETE)

    assert state.status is FleetRunStatus.COMPLETED
    assert journal.require_operation(operation_id) == report
    detail = journal.read_view().run_detail("run-1")
    assert detail is not None and detail.operations == [report]
    batch = journal.run_events("run-1")
    assert [event.event_type for event in batch.events] == [
        FleetRunEventType.RUN_ADMITTED,
        FleetRunEventType.RUN_STARTED,
        FleetRunEventType.REPOSITORY_CLAIMED,
        FleetRunEventType.REPOSITORY_EFFECT_STARTED,
        FleetRunEventType.REPOSITORY_COMPLETED,
        FleetRunEventType.RUN_COMPLETED,
    ]
    assert batch.events[4].operation_id == operation_id


def test_failed_fleet_commit_persists_neither_report_nor_completion_event(tmp_path: Path) -> None:
    journal, identity = running_journal(tmp_path)
    wrong = operation(identity, OperationAction.UPDATE, "run-1", "op-wrong")
    before = journal.run_events("run-1")

    with pytest.raises(InvalidRunTransition, match="action"):
        journal.commit_operation(wrong)

    assert journal.operation("op-wrong") is None
    after = journal.run_events("run-1")
    assert after.events == before.events
    assert after.run.progress.completed == 0


def test_fleet_report_cannot_be_committed_without_owning_run(tmp_path: Path) -> None:
    journal = Journal(LocalDatabase(tmp_path / "state.db"))
    identity = RepositoryIdentity(name="api", path=tmp_path / "api")
    report = operation(identity, OperationAction.INIT, "missing-run", "op-orphan")

    with pytest.raises(RunNotFound, match="Unknown fleet run"):
        journal.commit_operation(report)

    assert journal.operation("op-orphan") is None


def test_direct_operation_is_one_report_fact_without_run_event(tmp_path: Path) -> None:
    journal = Journal(LocalDatabase(tmp_path / "state.db"))
    identity = RepositoryIdentity(name="api", path=tmp_path / "api")
    report = operation(identity, OperationAction.PLAN, None, "op-direct")

    journal.commit_operation(report)

    assert journal.require_operation("op-direct") == report
    assert journal.history(identity.path) == [report]


def test_run_targets_are_immutable_and_own_progress_total(tmp_path: Path) -> None:
    journal = Journal(LocalDatabase(tmp_path / "state.db"))
    first = RepositoryIdentity(name="first", path=tmp_path / "first")
    second = RepositoryIdentity(name="second", path=tmp_path / "second")
    state = journal.admit_run("run-targets", OperationAction.INIT, [first, second])

    assert state.progress.total == 2
    with pytest.raises(Exception, match="already"):
        journal.admit_run("run-targets", OperationAction.INIT, [first])


def test_run_cannot_complete_before_every_target_has_committed_result(tmp_path: Path) -> None:
    journal = Journal(LocalDatabase(tmp_path / "state.db"))
    first = RepositoryIdentity(name="first", path=tmp_path / "first")
    second = RepositoryIdentity(name="second", path=tmp_path / "second")
    journal.admit_run("run-incomplete", OperationAction.INIT, [first, second])
    journal.start_run("run-incomplete")
    claim_effect(journal, "run-incomplete", first)
    journal.commit_operation(operation(first, OperationAction.INIT, "run-incomplete", "op-first"))

    with pytest.raises(InvalidRunTransition, match="every captured target"):
        journal.terminalize_run("run-incomplete", FleetRunTerminalIntent.COMPLETE)


def test_journal_has_no_in_memory_fact_store(tmp_path: Path) -> None:
    journal, identity = running_journal(tmp_path)
    journal.commit_operation(operation(identity, OperationAction.INIT, "run-1", "op-1"))

    assert not hasattr(journal, "_entries")
    assert not hasattr(journal, "_records_by_operation")
    assert not hasattr(journal, "_timeline_by_repository")
    assert not hasattr(journal, "_event_streams")
    assert not hasattr(journal, "_runs")
    assert journal.read_view().revision == 5


def test_read_view_is_pinned_to_one_journal_revision(tmp_path: Path) -> None:
    journal = Journal(LocalDatabase(tmp_path / "state.db"))
    identity = RepositoryIdentity(name="api", path=tmp_path / "api")
    journal.commit_operation(operation(identity, OperationAction.INIT, None, "op-init"))

    view = journal.read_view()
    journal.commit_operation(
        operation(identity, OperationAction.UPDATE, None, "op-update", Verdict.UNCHANGED)
    )

    pinned_init = view.current(identity.path, OperationAction.INIT)
    live_init = journal.current(identity.path, OperationAction.INIT)
    assert pinned_init is not None and pinned_init.freshness is ResultFreshness.CURRENT
    assert live_init is not None and live_init.freshness is ResultFreshness.STALE
    assert view.revision == 1
    assert journal.read_view().revision == 2


def test_journal_history_survives_restart_but_previous_session_result_is_stale(tmp_path: Path) -> None:
    database_path = tmp_path / "persistent.db"
    first_database = LocalDatabase(database_path)
    first = Journal(first_database)
    identity = RepositoryIdentity(name="api", path=tmp_path / "api")
    first.commit_operation(operation(identity, OperationAction.INIT, None, "op-persisted"))
    assert first.current(identity.path, OperationAction.INIT).freshness is ResultFreshness.CURRENT  # type: ignore[union-attr]

    restarted = Journal(LocalDatabase(database_path))
    current = restarted.current(identity.path, OperationAction.INIT)

    assert current is not None
    assert current.report.provenance.operation_id == "op-persisted"
    assert current.freshness is ResultFreshness.STALE
    assert [item.provenance.operation_id for item in restarted.history(identity.path)] == ["op-persisted"]


def _complete_run(
    journal: Journal,
    identity: RepositoryIdentity,
    *,
    run_id: str,
    action: OperationAction,
    operation_id: str,
    verdict: Verdict = Verdict.READY,
) -> None:
    journal.admit_run(run_id, action, [identity])
    journal.start_run(run_id)
    claim_effect(journal, run_id, identity)
    journal.commit_operation(operation(identity, action, run_id, operation_id, verdict))
    journal.terminalize_run(run_id, FleetRunTerminalIntent.COMPLETE)


def test_run_history_is_compact_newest_first_and_cursor_paged(tmp_path: Path) -> None:
    journal = Journal(LocalDatabase(tmp_path / "history.db"))
    identity = RepositoryIdentity(name="api", path=tmp_path / "api")
    _complete_run(journal, identity, run_id="run-1", action=OperationAction.INIT, operation_id="op-1")
    _complete_run(
        journal,
        identity,
        run_id="run-2",
        action=OperationAction.PLAN,
        operation_id="op-2",
        verdict=Verdict.FAILED,
    )
    _complete_run(journal, identity, run_id="run-3", action=OperationAction.VERIFY, operation_id="op-3")

    view = journal.read_view()
    first = view.run_history(limit=2)

    assert [item.run.fleet_run_id for item in first.items] == ["run-3", "run-2"]
    assert first.items[1].outcome.value == "ATTENTION_REQUIRED"
    assert first.next_before_revision == first.items[-1].admitted_revision
    assert first.journal_revision == view.revision
    assert not hasattr(first.items[0], "operations")

    second = view.run_history(limit=2, before_revision=first.next_before_revision)
    assert [item.run.fleet_run_id for item in second.items] == ["run-1"]
    assert second.next_before_revision is None


def test_run_history_view_is_pinned_while_new_runs_commit(tmp_path: Path) -> None:
    journal = Journal(LocalDatabase(tmp_path / "history-cut.db"))
    identity = RepositoryIdentity(name="api", path=tmp_path / "api")
    _complete_run(journal, identity, run_id="run-old", action=OperationAction.INIT, operation_id="op-old")
    pinned = journal.read_view()

    _complete_run(journal, identity, run_id="run-new", action=OperationAction.VERIFY, operation_id="op-new")

    assert [item.run.fleet_run_id for item in pinned.run_history().items] == ["run-old"]
    assert [item.run.fleet_run_id for item in journal.read_view().run_history().items] == [
        "run-new",
        "run-old",
    ]


def test_targeted_fleet_commit_rejects_operation_for_different_dependency(tmp_path: Path) -> None:
    from uv_fleet.core.models.target import DependencyTarget

    journal = Journal(LocalDatabase(tmp_path / "targeted.db"))
    identity = RepositoryIdentity(name="api", path=tmp_path / "api")
    owning_target = DependencyTarget(package="httpx")
    wrong_target = DependencyTarget(package="requests")
    journal.admit_run("run-targeted", OperationAction.PLAN, [identity], owning_target)
    journal.start_run("run-targeted")
    operation_id = claim_effect(journal, "run-targeted", identity)
    report = OperationReport(
        action=OperationAction.PLAN,
        target=wrong_target,
        provenance=create_operation_provenance(
            identity,
            fleet_run_id="run-targeted",
            operation_id=operation_id,
        ),
        repository=identity,
        execution_status=ExecutionStatus.COMPLETED,
        repository_verdict=Verdict.READY,
        reason_code=ReasonCode.READY,
    )
    before = journal.run_events("run-targeted")

    with pytest.raises(InvalidRunTransition, match="target"):
        journal.commit_operation(report)

    assert journal.operation(operation_id) is None
    assert journal.run_events("run-targeted").events == before.events


def test_pinned_read_view_folds_each_run_once_then_reuses_indexed_view(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    journal = Journal(LocalDatabase(tmp_path / "projection-context.db"))
    identity = RepositoryIdentity(name="api", path=tmp_path / "api")
    _complete_run(journal, identity, run_id="run-1", action=OperationAction.INIT, operation_id="op-1")
    _complete_run(journal, identity, run_id="run-2", action=OperationAction.PLAN, operation_id="op-2")

    import uv_fleet.runtime.journal_index as journal_index

    original = journal_index.project_fleet_run
    calls = 0

    def counting_projection(events, resolver):
        nonlocal calls
        calls += 1
        return original(events, resolver)

    monkeypatch.setattr(journal_index, "project_fleet_run", counting_projection)
    view = journal.read_view()
    assert calls == 2

    assert view.run_detail("run-1") is not None
    assert view.latest_run_detail(OperationAction.PLAN) is not None
    assert len(view.run_history().items) == 2
    assert calls == 2


def test_repeated_unchanged_reads_reuse_verified_read_cut(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import uv_fleet.runtime.journal_store as journal_store_module

    journal = Journal(LocalDatabase(tmp_path / "read-cache.db"))
    identity = RepositoryIdentity(name="api", path=tmp_path / "api")
    journal.commit_operation(operation(identity, OperationAction.INIT, None, "op-cache"))

    original = journal_store_module.JournalFactStore.load_entries
    calls = 0

    def counting_load_entries(self, connection):
        nonlocal calls
        calls += 1
        return original(self, connection)

    monkeypatch.setattr(journal_store_module.JournalFactStore, "load_entries", counting_load_entries)
    first = journal.read_view()
    second = journal.read_view()

    assert first.revision == second.revision == 1
    assert calls == 1
