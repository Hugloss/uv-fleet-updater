from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from uv_fleet.core.models.enums import FleetRunEventType, OperationAction
from uv_fleet.core.models.operation import OperationReport
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.models.run import FleetRunEvent, FleetRunEventBatch, FleetRunState
from uv_fleet.core.run_projection import project_fleet_run
from uv_fleet.core.time import utc_now
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.journal_view import (
    CurrentOperation,
    FleetOperationCommitted,
    JournalEntry,
    JournalReadView,
    OperationCommitted,
    RunEventCommitted,
    active_run_state,
    events,
    operation,
    project,
)


class Journal:
    """Append-only SQLite writer for operation and fleet-run facts."""

    def __init__(self, database: LocalDatabase) -> None:
        self._database = database

    def read_view(self) -> JournalReadView:
        with self._database.transaction() as connection:
            return read_journal_view(connection, self._database.session_id)

    def commit_operation(self, report: OperationReport) -> None:
        canonical = report.model_copy(deep=True)
        operation_id = canonical.provenance.operation_id
        with self._database.transaction(write=True) as connection:
            entries = load_entries(connection)
            if operation(entries, operation_id) is not None:
                raise ValueError(f"Operation already exists in journal: {operation_id}")
            fleet_run_id = canonical.provenance.fleet_run_id
            if fleet_run_id is None:
                self._append(connection, "OPERATION", report=canonical)
                return
            run_events = events(entries, fleet_run_id)
            candidate = FleetRunEvent(
                sequence=len(run_events) + 1,
                fleet_run_id=fleet_run_id,
                event_type=FleetRunEventType.REPOSITORY_COMPLETED,
                operation_id=operation_id,
            )

            def resolver(candidate_id: str) -> OperationReport | None:
                if candidate_id == operation_id:
                    return canonical
                return operation(entries, candidate_id)

            project_fleet_run([*run_events, candidate], resolver)
            self._append(connection, "FLEET_OPERATION", report=canonical, event=candidate)

    def operation(self, operation_id: str) -> OperationReport | None:
        return self.read_view().operation(operation_id)

    def require_operation(self, operation_id: str) -> OperationReport:
        return self.read_view().require_operation(operation_id)

    def current(
        self, repository: Path | str, action: OperationAction, target: OperationTarget | None = None
    ) -> CurrentOperation | None:
        return self.read_view().current(repository, action, target)

    def history(
        self,
        repository: Path | str,
        *,
        action: OperationAction | None = None,
    ) -> list[OperationReport]:
        return self.read_view().history(repository, action=action)

    def create_run(
        self, fleet_run_id: str, action: OperationAction, target: OperationTarget | None = None
    ) -> FleetRunState:
        with self._database.transaction(write=True) as connection:
            entries = load_entries(connection)
            active = active_run_state(entries)
            if active is not None:
                raise ValueError(
                    f"Fleet run {active.fleet_run_id} ({active.action.value}) is already "
                    f"{active.status.value.lower()}"
                )
            if events(entries, fleet_run_id, required=False):
                raise ValueError(f"Fleet run already exists: {fleet_run_id}")
            event = FleetRunEvent(
                sequence=1,
                fleet_run_id=fleet_run_id,
                event_type=FleetRunEventType.RUN_QUEUED,
                action=action,
                target=target,
            )
            state = project(entries, [event])
            self._append(connection, "RUN_EVENT", event=event)
            return state

    def capture_targets(self, fleet_run_id: str, targets: list[RepositoryIdentity]) -> FleetRunState:
        return self._append_run_event(
            fleet_run_id,
            FleetRunEventType.TARGETS_CAPTURED,
            targets=targets,
        )

    def start_run(self, fleet_run_id: str) -> FleetRunState:
        return self._append_run_event(fleet_run_id, FleetRunEventType.RUN_STARTED)

    def start_repository(self, fleet_run_id: str, repository_id: str) -> None:
        self._append_run_event(
            fleet_run_id,
            FleetRunEventType.REPOSITORY_STARTED,
            repository_id=repository_id,
        )

    def request_cancel(self, fleet_run_id: str) -> FleetRunState:
        return self._append_run_event(fleet_run_id, FleetRunEventType.RUN_CANCEL_REQUESTED)

    def complete_run(self, fleet_run_id: str) -> FleetRunState:
        return self._append_run_event(fleet_run_id, FleetRunEventType.RUN_COMPLETED)

    def cancel_run(self, fleet_run_id: str) -> FleetRunState:
        return self._append_run_event(fleet_run_id, FleetRunEventType.RUN_CANCELLED)

    def fail_run(self, fleet_run_id: str, error: str) -> FleetRunState:
        return self._append_run_event(fleet_run_id, FleetRunEventType.RUN_FAILED, error=error)

    def active_run(self) -> FleetRunState | None:
        return self.read_view().active_run()

    def run_events(self, fleet_run_id: str, after: int = 0) -> FleetRunEventBatch:
        return self.read_view().run_events(fleet_run_id, after)

    def _append_run_event(
        self,
        fleet_run_id: str,
        event_type: FleetRunEventType,
        **payload: object,
    ) -> FleetRunState:
        with self._database.transaction(write=True) as connection:
            entries = load_entries(connection)
            run_events = events(entries, fleet_run_id)
            candidate = FleetRunEvent(
                sequence=len(run_events) + 1,
                fleet_run_id=fleet_run_id,
                event_type=event_type,
                **payload,
            )
            state = project(entries, [*run_events, candidate])
            self._append(connection, "RUN_EVENT", event=candidate)
            return state

    def _append(
        self,
        connection: sqlite3.Connection,
        kind: str,
        *,
        report: OperationReport | None = None,
        event: FleetRunEvent | None = None,
    ) -> None:
        connection.execute(
            """
            INSERT INTO journal_entries(
                session_id, kind, report_json, event_json, committed_at
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (
                self._database.session_id,
                kind,
                report.model_dump_json() if report is not None else None,
                event.model_dump_json() if event is not None else None,
                utc_now().isoformat(),
            ),
        )


def load_entries(connection: sqlite3.Connection) -> list[JournalEntry]:
    rows = connection.execute(
        """
        SELECT revision, session_id, kind, report_json, event_json
        FROM journal_entries
        ORDER BY revision
        """
    ).fetchall()
    result: list[JournalEntry] = []
    for row in rows:
        revision = int(row["revision"])
        session_id = str(row["session_id"])
        kind = str(row["kind"])
        report = (
            OperationReport.model_validate(json.loads(str(row["report_json"])))
            if row["report_json"] is not None
            else None
        )
        event = (
            FleetRunEvent.model_validate(json.loads(str(row["event_json"])))
            if row["event_json"] is not None
            else None
        )
        if kind == "OPERATION" and report is not None:
            result.append(OperationCommitted(revision, session_id, report))
        elif kind == "RUN_EVENT" and event is not None:
            result.append(RunEventCommitted(revision, session_id, event))
        elif kind == "FLEET_OPERATION" and report is not None and event is not None:
            result.append(FleetOperationCommitted(revision, session_id, report, event))
        else:
            raise RuntimeError(f"Invalid journal row at revision {revision}")
    return result


def read_journal_view(connection: sqlite3.Connection, session_id: str) -> JournalReadView:
    entries = tuple(load_entries(connection))
    revision = entries[-1].revision if entries else 0
    return JournalReadView(revision=revision, session_id=session_id, _entries=entries)
