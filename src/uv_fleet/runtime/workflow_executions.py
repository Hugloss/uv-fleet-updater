from __future__ import annotations

import json
import sqlite3
from uuid import uuid4

from uv_fleet.core.errors import WorkflowExecutionActive, WorkflowExecutionStale
from uv_fleet.runtime.durable_revision import require_durable_revision
from uv_fleet.core.identity import workflow_step_fleet_run_id
from uv_fleet.core.models.workflow import WorkflowDefinition, WorkflowExecution, WorkflowExecutionPlan, WorkflowFailure
from uv_fleet.core.time import utc_now
from uv_fleet.core.vocabulary import WorkflowExecutionStatus
from uv_fleet.runtime.database import LocalDatabase

_TERMINAL = (
    WorkflowExecutionStatus.COMPLETED,
    WorkflowExecutionStatus.ATTENTION_REQUIRED,
    WorkflowExecutionStatus.FAILED,
    WorkflowExecutionStatus.CANCELLED,
)


class WorkflowExecutionStore:
    """SQLite owner for workflow execution facts and atomic step claims."""

    def __init__(self, database: LocalDatabase) -> None:
        self._database = database

    def executions(self, workflow_id: str, *, limit: int = 20) -> list[WorkflowExecution]:
        with self._database.transaction() as connection:
            rows = connection.execute(
                "SELECT * FROM workflow_executions WHERE workflow_id=? ORDER BY started_at DESC LIMIT ?",
                (workflow_id, limit),
            ).fetchall()
        return [_execution(row) for row in rows]

    def get(self, workflow_run_id: str) -> WorkflowExecution:
        with self._database.transaction() as connection:
            row = connection.execute(
                "SELECT * FROM workflow_executions WHERE workflow_run_id=?",
                (workflow_run_id,),
            ).fetchone()
        if row is None:
            raise WorkflowExecutionStale(f"Workflow execution no longer exists: {workflow_run_id}")
        return _execution(row)

    def active(self) -> list[WorkflowExecution]:
        with self._database.transaction() as connection:
            return self.active_in(connection)

    def active_in(self, connection: sqlite3.Connection) -> list[WorkflowExecution]:
        terminal = tuple(status.value for status in _TERMINAL)
        placeholders = ",".join("?" for _ in terminal)
        rows = connection.execute(
            f"SELECT * FROM workflow_executions WHERE status NOT IN ({placeholders}) ORDER BY started_at",
            terminal,
        ).fetchall()
        return [_execution(row) for row in rows]

    def begin(self, definition: WorkflowDefinition, *, expected_durable_revision: int) -> WorkflowExecution:
        execution = WorkflowExecution(
            workflow_run_id=f"workflow-run-{uuid4().hex}",
            workflow_id=definition.workflow_id,
            plan=WorkflowExecutionPlan.from_definition(definition),
            status=WorkflowExecutionStatus.QUEUED,
            step_index=0,
            record_version=0,
            started_at=utc_now(),
        )
        try:
            with self._database.transaction(write=True) as connection:
                require_durable_revision(connection, expected_durable_revision)
                self._insert(connection, execution)
        except sqlite3.IntegrityError as exc:
            raise WorkflowExecutionActive(f"Workflow {definition.workflow_id} already has an active execution") from exc
        return execution

    def claim_current_step(self, execution: WorkflowExecution) -> WorkflowExecution:
        """Atomically persist the FleetRun identity before any step side effect can start."""
        with self._database.transaction(write=True) as connection:
            row = connection.execute(
                "SELECT * FROM workflow_executions WHERE workflow_run_id=?",
                (execution.workflow_run_id,),
            ).fetchone()
            if row is None:
                raise WorkflowExecutionStale(
                    f"Workflow execution no longer exists: {execution.workflow_run_id}"
                )
            current = _execution(row)
            if current.finished_at is not None or current.step_index != execution.step_index:
                return current
            if len(current.fleet_run_ids) > current.step_index:
                return current
            if len(current.fleet_run_ids) != current.step_index:
                raise WorkflowExecutionStale(
                    f"Workflow execution has inconsistent step claims: {current.workflow_run_id}"
                )
            fleet_run_id = workflow_step_fleet_run_id(current.workflow_run_id, current.step_index)
            claimed = current.model_copy(
                update={
                    "status": WorkflowExecutionStatus.RUNNING,
                    "fleet_run_ids": [*current.fleet_run_ids, fleet_run_id],
                    "record_version": current.record_version + 1,
                }
            )
            self._update(connection, claimed, expected_revision=current.record_version)
            return claimed

    def save(self, execution: WorkflowExecution) -> WorkflowExecution:
        """Compare-and-set one execution transition; stale writers may never overwrite newer state."""
        updated = execution.model_copy(update={"record_version": execution.record_version + 1})
        with self._database.transaction(write=True) as connection:
            self._update(connection, updated, expected_revision=execution.record_version)
        return updated

    def latest(self, workflow_run_id: str) -> WorkflowExecution:
        return self.get(workflow_run_id)

    def _insert(self, connection: sqlite3.Connection, execution: WorkflowExecution) -> None:
        failure_json = execution.failure.model_dump_json() if execution.failure is not None else None
        connection.execute(
            "INSERT INTO workflow_executions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                execution.workflow_run_id,
                execution.workflow_id,
                execution.plan.model_dump_json(),
                execution.status.value,
                execution.step_index,
                json.dumps(execution.fleet_run_ids),
                execution.attention_count,
                failure_json,
                execution.started_at.isoformat(),
                execution.finished_at.isoformat() if execution.finished_at else None,
                execution.record_version,
            ),
        )

    def _update(
        self,
        connection: sqlite3.Connection,
        execution: WorkflowExecution,
        *,
        expected_revision: int,
    ) -> None:
        failure_json = execution.failure.model_dump_json() if execution.failure is not None else None
        cursor = connection.execute(
            """
            UPDATE workflow_executions
            SET status=?, step_index=?, fleet_run_ids_json=?, attention_count=?,
                failure_json=?, finished_at=?, record_version=?
            WHERE workflow_run_id=? AND record_version=?
            """,
            (
                execution.status.value,
                execution.step_index,
                json.dumps(execution.fleet_run_ids),
                execution.attention_count,
                failure_json,
                execution.finished_at.isoformat() if execution.finished_at else None,
                execution.record_version,
                execution.workflow_run_id,
                expected_revision,
            ),
        )
        if cursor.rowcount != 1:
            raise WorkflowExecutionStale(
                f"Workflow execution changed concurrently: {execution.workflow_run_id}"
            )


def _execution(row: sqlite3.Row) -> WorkflowExecution:
    failure = WorkflowFailure.model_validate_json(row["failure_json"]) if row["failure_json"] else None
    return WorkflowExecution(
        workflow_run_id=row["workflow_run_id"],
        workflow_id=row["workflow_id"],
        plan=WorkflowExecutionPlan.model_validate_json(row["plan_json"]),
        status=WorkflowExecutionStatus(row["status"]),
        step_index=int(row["step_index"]),
        fleet_run_ids=json.loads(row["fleet_run_ids_json"]),
        attention_count=int(row["attention_count"]),
        failure=failure,
        started_at=row["started_at"],
        finished_at=row["finished_at"] if row["finished_at"] else None,
        record_version=int(row["record_version"]),
    )
