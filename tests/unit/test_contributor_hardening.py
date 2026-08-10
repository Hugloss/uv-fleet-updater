from __future__ import annotations

from pathlib import Path

import pytest

from uv_fleet.cli import main as cli_main
from uv_fleet.core.identity import canonical_repository_path, repository_id
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.vocabulary import OperationAction
from uv_fleet.runtime.execution import ExecutionCoordinator
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.execution.sqlite_lease import SQLiteExecutionLeaseStore
from uv_fleet.runtime.journal import Journal


def test_repository_identity_is_stable_for_equivalent_canonical_paths(tmp_path: Path) -> None:
    repository = tmp_path / "repos" / "api"
    repository.mkdir(parents=True)
    equivalent = repository.parent / "." / "api"

    assert canonical_repository_path(equivalent) == repository.resolve()
    assert repository_id(equivalent) == repository_id(repository)
    assert repository_id(repository).startswith("repo-")


def test_execution_coordinator_releases_lease_when_worker_raises(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    coordinator = ExecutionCoordinator(SQLiteExecutionLeaseStore(database))
    ticket = coordinator.reserve_direct()

    with pytest.raises(RuntimeError, match="boom"):
        with coordinator.activate(ticket):
            raise RuntimeError("boom")

    replacement = coordinator.reserve_direct()
    coordinator.abandon(replacement)


def test_execution_session_treats_lost_sqlite_lease_as_cancellation(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    leases = SQLiteExecutionLeaseStore(database)
    coordinator = ExecutionCoordinator(leases)
    ticket = coordinator.reserve_fleet("fleet-test")

    with coordinator.activate(ticket) as session:
        with database.transaction(write=True, revisioned=False) as connection:
            connection.execute("DELETE FROM execution_lease WHERE singleton = 1")
        assert session.cancel_requested() is True


def test_dev_explain_run_traces_durable_lifecycle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    database_path = tmp_path / "state.db"
    monkeypatch.setenv("UV_FLEET_DB", str(database_path))
    database = LocalDatabase(database_path)
    journal = Journal(database)
    repository = RepositoryIdentity(name="api", path=tmp_path / "api")

    journal.create_run("fleet-trace", OperationAction.INIT)
    journal.capture_targets("fleet-trace", [repository])
    journal.start_run("fleet-trace")
    journal.start_repository("fleet-trace", repository.repository_id)
    journal.fail_run("fleet-trace", "fixture failure")

    assert cli_main(["dev", "explain-run", "fleet-trace"]) == 0
    output = capsys.readouterr().out
    assert "Run: fleet-trace" in output
    assert "Capability: init" in output
    assert "RUN_QUEUED" in output
    assert "RUN_FAILED" in output
