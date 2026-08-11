from __future__ import annotations

import sqlite3

from uv_fleet.core.identity import repository_attempt_operation_id
from pathlib import Path

from uv_fleet.core.errors import InvalidRunTransition, JournalConflict
from uv_fleet.core.vocabulary import FleetRunEventType, FleetRunStatus, FleetRunTerminalIntent, OperationAction
from uv_fleet.core.models.operation import OperationReport
from uv_fleet.core.models.provenance import RepositoryStateFingerprint
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.models.run import FleetRunEvent, FleetRunEventBatch, FleetRunFailure, FleetRunState
from uv_fleet.core.run_projection import project_fleet_run
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.journal_view import CurrentOperation, JournalReadView
from uv_fleet.runtime.journal_store import JournalFactStore
from uv_fleet.runtime.journal_projection import (
    active_run as active_run_state,
    operation,
    project_run as project,
    run_events as events,
)


class Journal:
    """Append-only SQLite writer for operation and fleet-run facts."""

    def __init__(self, database: LocalDatabase) -> None:
        self._database = database
        self._facts = JournalFactStore(database)

    def read_view(self) -> JournalReadView:
        with self._database.transaction() as connection:
            return self.read_view_from_connection(connection)

    def read_view_from_connection(self, connection: sqlite3.Connection) -> JournalReadView:
        return self._facts.read_view(connection)

    def commit_operation(self, report: OperationReport) -> None:
        canonical = report.model_copy(deep=True)
        operation_id = canonical.provenance.operation_id
        with self._database.transaction(write=True) as connection:
            entries = self._facts.load_entries(connection)
            existing = operation(entries, operation_id)
            if existing is not None:
                if existing == canonical:
                    return
                raise JournalConflict(
                    f"Operation identity {operation_id} is already bound to another report"
                )
            fleet_run_id = canonical.provenance.fleet_run_id
            if fleet_run_id is None:
                self._facts.append(connection, report=canonical)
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
            self._facts.append(connection, report=canonical, event=candidate)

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

    def admit_run(
        self,
        fleet_run_id: str,
        action: OperationAction,
        targets: list[RepositoryIdentity],
        target: OperationTarget | None = None,
    ) -> FleetRunState:
        """Commit run identity, operation intent and immutable targets as one durable fact."""
        with self._database.transaction(write=True) as connection:
            return self.admit_run_in(connection, fleet_run_id, action, targets, target)

    def admit_run_in(
        self,
        connection: sqlite3.Connection,
        fleet_run_id: str,
        action: OperationAction,
        targets: list[RepositoryIdentity],
        target: OperationTarget | None = None,
    ) -> FleetRunState:
        """Admit a FleetRun inside the caller's atomic execution-admission transaction."""
        entries = self._facts.load_entries(connection)
        active = active_run_state(entries)
        if active is not None:
            raise JournalConflict(
                f"Fleet run {active.fleet_run_id} ({active.action.value}) is already "
                f"{active.status.value.lower()}"
            )
        if events(entries, fleet_run_id, required=False):
            raise JournalConflict(f"Fleet run already exists: {fleet_run_id}")
        admitted = FleetRunEvent(
            sequence=1,
            fleet_run_id=fleet_run_id,
            event_type=FleetRunEventType.RUN_ADMITTED,
            action=action,
            target=target,
            targets=targets,
        )
        state = project(entries, [admitted])
        self._facts.append(connection, event=admitted)
        return state

    def start_run(self, fleet_run_id: str) -> FleetRunState:
        return self._append_run_event(fleet_run_id, FleetRunEventType.RUN_STARTED)

    def claim_repository(
        self,
        fleet_run_id: str,
        repository_id: str,
        *,
        baseline: RepositoryStateFingerprint,
    ) -> str:
        """Durably bind repository, operation identity and baseline before any external effect."""
        operation_id = repository_attempt_operation_id(fleet_run_id, repository_id)
        self._append_run_event(
            fleet_run_id,
            FleetRunEventType.REPOSITORY_CLAIMED,
            repository_id=repository_id,
            operation_id=operation_id,
            baseline=baseline,
        )
        return operation_id

    def start_repository_effect(
        self,
        fleet_run_id: str,
        repository_id: str,
        operation_id: str,
    ) -> FleetRunState:
        """Cross the durable effect boundary only after cancellation/state preconditions pass."""
        return self._append_run_event(
            fleet_run_id,
            FleetRunEventType.REPOSITORY_EFFECT_STARTED,
            repository_id=repository_id,
            operation_id=operation_id,
        )

    def request_cancel_in(
        self, connection: sqlite3.Connection, fleet_run_id: str
    ) -> FleetRunState:
        """Append the durable cancel request inside a caller-owned atomic transaction."""
        return self._append_run_event_in(
            connection, fleet_run_id, FleetRunEventType.RUN_CANCEL_REQUESTED
        )

    def terminalize_run(
        self,
        fleet_run_id: str,
        intent: FleetRunTerminalIntent,
        failure: FleetRunFailure | None = None,
    ) -> FleetRunState:
        """Serialize competing completion/cancellation/failure intents in one Journal transaction."""
        with self._database.transaction(write=True) as connection:
            entries = self._facts.load_entries(connection)
            run_events = events(entries, fleet_run_id)
            state = project(entries, run_events)
            if state.status.terminal:
                return state
            if state.status is FleetRunStatus.CANCELLING:
                event_type = FleetRunEventType.RUN_CANCELLED
                payload: dict[str, object] = {}
            elif intent is FleetRunTerminalIntent.COMPLETE:
                event_type = FleetRunEventType.RUN_COMPLETED
                payload = {}
            elif intent is FleetRunTerminalIntent.CANCEL:
                event_type = FleetRunEventType.RUN_CANCELLED
                payload = {}
            else:
                if failure is None:
                    raise InvalidRunTransition("Failed terminalization requires a structured failure")
                event_type = FleetRunEventType.RUN_FAILED
                payload = {"failure": failure}
            candidate = FleetRunEvent(
                sequence=len(run_events) + 1,
                fleet_run_id=fleet_run_id,
                event_type=event_type,
                **payload,
            )
            terminal = project(entries, [*run_events, candidate])
            self._facts.append(connection, event=candidate)
            return terminal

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
            return self._append_run_event_in(connection, fleet_run_id, event_type, **payload)

    def _append_run_event_in(
        self,
        connection: sqlite3.Connection,
        fleet_run_id: str,
        event_type: FleetRunEventType,
        **payload: object,
    ) -> FleetRunState:
        entries = self._facts.load_entries(connection)
        run_events = events(entries, fleet_run_id)
        candidate = FleetRunEvent(
            sequence=len(run_events) + 1,
            fleet_run_id=fleet_run_id,
            event_type=event_type,
            **payload,
        )
        state = project(entries, [*run_events, candidate])
        self._facts.append(connection, event=candidate)
        return state
