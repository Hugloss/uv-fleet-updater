from pathlib import Path

from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.execution import ExecutionCoordinator
from uv_fleet.runtime.state import LocalState
from uv_fleet.services.run_recovery import FleetRunRecovery


def test_locations_round_trip_in_sqlite(tmp_path: Path) -> None:
    location = tmp_path / "repos"
    location.mkdir()
    state = LocalState(LocalDatabase(tmp_path / "state.db"))

    assert state.add_location(location) == [location.resolve()]
    assert list(state.read_view().locations) == [location.resolve()]
    assert state.remove_location(location) == []


def test_locations_persist_across_application_restart(tmp_path: Path) -> None:
    location = tmp_path / "repos"
    location.mkdir()
    database = tmp_path / "state.db"

    LocalState(LocalDatabase(database)).add_location(location)
    restarted = LocalState(LocalDatabase(database))

    assert list(restarted.read_view().locations) == [location.resolve()]


def test_state_read_view_pins_scope_locations_and_journal_to_one_cut(tmp_path: Path) -> None:
    from uv_fleet.core.vocabulary import ExecutionStatus, OperationAction, ResultFreshness, Verdict
    from uv_fleet.core.models.explanation import ReasonCode
    from uv_fleet.core.models.operation import OperationReport
    from uv_fleet.core.models.provenance import create_operation_provenance
    from uv_fleet.core.models.repository import RepositoryIdentity

    database = LocalDatabase(tmp_path / "state-cut.db")
    state = LocalState(database)
    first_root = tmp_path / "first"
    second_root = tmp_path / "second"
    first_root.mkdir()
    second_root.mkdir()
    repository = first_root / "api"
    repository.mkdir()
    identity = RepositoryIdentity(name="api", path=repository)
    state.add_location(first_root)
    state.exclude(repository, "Pinned exclusion")
    state.journal.commit_operation(
        OperationReport(
            action=OperationAction.INIT,
            provenance=create_operation_provenance(identity, operation_id="op-init"),
            repository=identity,
            execution_status=ExecutionStatus.COMPLETED,
            repository_verdict=Verdict.READY,
            reason_code=ReasonCode.READY,
        )
    )

    pinned = state.read_view()
    state.add_location(second_root)
    state.include(repository)
    state.journal.commit_operation(
        OperationReport(
            action=OperationAction.UPDATE,
            provenance=create_operation_provenance(identity, operation_id="op-update"),
            repository=identity,
            execution_status=ExecutionStatus.COMPLETED,
            repository_verdict=Verdict.UPDATED,
            reason_code=ReasonCode.DEPENDENCIES_UPDATED,
        )
    )
    live = state.read_view()

    pinned_init = pinned.journal.current(repository, OperationAction.INIT)
    live_init = live.journal.current(repository, OperationAction.INIT)
    assert pinned.locations == (first_root.resolve(),)
    assert str(repository.resolve()) in pinned.exclusions
    assert pinned_init is not None and pinned_init.freshness is ResultFreshness.CURRENT
    assert live.locations == (first_root.resolve(), second_root.resolve())
    assert str(repository.resolve()) not in live.exclusions
    assert live_init is not None and live_init.freshness is ResultFreshness.STALE
    assert pinned.durable_revision < live.durable_revision
    assert pinned.journal.revision < live.journal.revision


def test_application_restart_fails_interrupted_fleet_run(tmp_path: Path) -> None:
    from uv_fleet.core.vocabulary import FleetRunStatus, OperationAction
    from uv_fleet.core.models.repository import RepositoryIdentity

    database_path = tmp_path / "state.db"
    first = LocalState(LocalDatabase(database_path))
    target = RepositoryIdentity(name="api", path=tmp_path / "api")
    first.journal.admit_run("run-interrupted", OperationAction.INIT, [target])
    first.journal.start_run("run-interrupted")

    restarted = LocalState(LocalDatabase(database_path))
    FleetRunRecovery(restarted.journal, ExecutionCoordinator.for_database(restarted.database)).recover()
    detail = restarted.journal.read_view().run_detail("run-interrupted")

    assert detail is not None
    assert detail.run.status is FleetRunStatus.FAILED
    assert detail.run.failure is not None
    assert detail.run.failure.code == "RUN_INTERRUPTED_BY_RESTART"
    assert detail.run.failure.message == "Application restarted before any repository operation durably completed"
    assert restarted.journal.active_run() is None


def test_restart_does_not_fail_run_still_owned_by_live_execution_lease(tmp_path: Path) -> None:
    from uv_fleet.core.vocabulary import FleetRunStatus, OperationAction
    from uv_fleet.core.models.repository import RepositoryIdentity
    from uv_fleet.runtime.execution.sqlite_lease import SQLiteExecutionLeaseStore

    database_path = tmp_path / "live-owner.db"
    database = LocalDatabase(database_path)
    first = LocalState(database)
    leases = SQLiteExecutionLeaseStore(database)
    lease = leases.acquire_fleet_with("run-live", expected_durable_revision=database.durable_revision(), mutate=lambda _connection: None)[0]
    target = RepositoryIdentity(name="api", path=tmp_path / "api")
    first.journal.admit_run("run-live", OperationAction.INIT, [target])
    first.journal.start_run("run-live")

    restarted = LocalState(LocalDatabase(database_path))
    FleetRunRecovery(restarted.journal, ExecutionCoordinator.for_database(restarted.database)).recover()
    detail = restarted.journal.read_view().run_detail("run-live")

    assert detail is not None
    assert detail.run.status is FleetRunStatus.RUNNING
    leases.release(lease)


def test_restart_finalizes_abandoned_cancellation_as_cancelled(tmp_path: Path) -> None:
    from uv_fleet.core.vocabulary import FleetRunStatus, OperationAction
    from uv_fleet.core.models.repository import RepositoryIdentity

    database_path = tmp_path / "cancel-recovery.db"
    first = LocalState(LocalDatabase(database_path))
    target = RepositoryIdentity(name="api", path=tmp_path / "api")
    first.journal.admit_run("run-cancel", OperationAction.INIT, [target])
    first.journal.start_run("run-cancel")
    with first.database.transaction(write=True) as connection:
        first.journal.request_cancel_in(connection, "run-cancel")

    restarted = LocalState(LocalDatabase(database_path))
    FleetRunRecovery(restarted.journal, ExecutionCoordinator.for_database(restarted.database)).recover()
    detail = restarted.journal.read_view().run_detail("run-cancel")

    assert detail is not None
    assert detail.run.status is FleetRunStatus.CANCELLED
    assert restarted.journal.active_run() is None


def test_durable_revision_tracks_scope_writes_without_journal_writes(tmp_path: Path) -> None:
    state = LocalState(LocalDatabase(tmp_path / "state-revision.db"))
    repository = tmp_path / "repo"
    repository.mkdir()

    initial = state.read_view()
    state.exclude(repository, "scope change")
    changed = state.read_view()

    assert initial.journal.revision == changed.journal.revision == 0
    assert changed.durable_revision > initial.durable_revision


def test_state_read_view_uses_one_sqlite_snapshot_during_concurrent_commit(
    tmp_path: Path, monkeypatch,
) -> None:
    from threading import Thread

    from uv_fleet.core.vocabulary import ExecutionStatus, OperationAction, ResultFreshness, Verdict
    from uv_fleet.core.models.explanation import ReasonCode
    from uv_fleet.core.models.operation import OperationReport
    from uv_fleet.core.models.provenance import create_operation_provenance
    from uv_fleet.core.models.repository import RepositoryIdentity

    state = LocalState(LocalDatabase(tmp_path / "concurrent-cut.db"))
    root = tmp_path / "repos"
    root.mkdir()
    repository = root / "api"
    repository.mkdir()
    identity = RepositoryIdentity(name="api", path=repository)
    state.add_location(root)
    state.journal.commit_operation(
        OperationReport(
            action=OperationAction.INIT,
            provenance=create_operation_provenance(identity, operation_id="op-init"),
            repository=identity,
            execution_status=ExecutionStatus.COMPLETED,
            repository_verdict=Verdict.READY,
            reason_code=ReasonCode.READY,
        )
    )

    original_locations = LocalState._locations
    errors: list[BaseException] = []

    def write_after_reader_started() -> None:
        try:
            state.journal.commit_operation(
                OperationReport(
                    action=OperationAction.UPDATE,
                    provenance=create_operation_provenance(identity, operation_id="op-update"),
                    repository=identity,
                    execution_status=ExecutionStatus.COMPLETED,
                    repository_verdict=Verdict.UPDATED,
                    reason_code=ReasonCode.DEPENDENCIES_UPDATED,
                )
            )
            state.exclude(repository, "committed after read transaction began")
        except Exception as exc:  # pragma: no cover - surfaced by assertion below
            errors.append(exc)

    def locations_with_concurrent_write(connection):
        result = original_locations(connection)
        thread = Thread(target=write_after_reader_started)
        thread.start()
        thread.join(timeout=10)
        assert not thread.is_alive()
        return result

    monkeypatch.setattr(LocalState, "_locations", staticmethod(locations_with_concurrent_write))
    pinned = state.read_view()
    monkeypatch.setattr(LocalState, "_locations", staticmethod(original_locations))
    assert not errors

    pinned_init = pinned.journal.current(repository, OperationAction.INIT)
    assert pinned_init is not None and pinned_init.freshness is ResultFreshness.CURRENT
    assert pinned.journal.current(repository, OperationAction.UPDATE) is None
    assert str(repository.resolve()) not in pinned.exclusions

    live = state.read_view()
    live_init = live.journal.current(repository, OperationAction.INIT)
    assert live_init is not None and live_init.freshness is ResultFreshness.STALE
    assert live.journal.current(repository, OperationAction.UPDATE) is not None
    assert str(repository.resolve()) in live.exclusions
    assert live.durable_revision > pinned.durable_revision
