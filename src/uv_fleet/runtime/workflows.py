from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from uuid import uuid4

from pydantic import TypeAdapter

from uv_fleet.core.errors import WorkflowExecutionActive, WorkflowNotFound
from uv_fleet.core.vocabulary import WorkflowExecutionStatus
from uv_fleet.core.models.workflow import WorkflowCreate, WorkflowDefinition, WorkflowExecution, WorkflowStep
from uv_fleet.core.time import utc_now
from uv_fleet.runtime.database import LocalDatabase

_STEPS = TypeAdapter(list[WorkflowStep])


class WorkflowStore:
    """SQLite owner for saved workflow definitions and workflow orchestration facts."""

    def __init__(self, database: LocalDatabase) -> None:
        self._database = database

    def definitions(self) -> list[WorkflowDefinition]:
        with self._database.transaction() as connection:
            rows = connection.execute("SELECT * FROM workflow_definitions ORDER BY name, workflow_id").fetchall()
        return [_definition(row) for row in rows]

    def get(self, workflow_id: str) -> WorkflowDefinition:
        with self._database.transaction() as connection:
            row = connection.execute("SELECT * FROM workflow_definitions WHERE workflow_id = ?", (workflow_id,)).fetchone()
        if row is None:
            raise WorkflowNotFound(f"Unknown workflow: {workflow_id}")
        return _definition(row)

    def create(self, request: WorkflowCreate) -> WorkflowDefinition:
        now = utc_now()
        workflow = WorkflowDefinition(
            workflow_id=f"workflow-{uuid4().hex}", created_at=now, updated_at=now, **request.model_dump()
        )
        with self._database.transaction(write=True) as connection:
            connection.execute(
                "INSERT INTO workflow_definitions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    workflow.workflow_id, workflow.name, int(workflow.enabled), workflow.interval_minutes,
                    int(workflow.run_on_start), int(workflow.stop_on_attention),
                    json.dumps([step.model_dump(mode="json") for step in workflow.steps], sort_keys=True),
                    workflow.created_at.isoformat(), workflow.updated_at.isoformat(),
                ),
            )
        return workflow

    def replace(self, workflow_id: str, request: WorkflowCreate) -> WorkflowDefinition:
        current = self.get(workflow_id)
        workflow = WorkflowDefinition(
            workflow_id=workflow_id, created_at=current.created_at, updated_at=utc_now(), **request.model_dump()
        )
        with self._database.transaction(write=True) as connection:
            connection.execute(
                "UPDATE workflow_definitions SET name=?, enabled=?, interval_minutes=?, run_on_start=?, stop_on_attention=?, steps_json=?, updated_at=? WHERE workflow_id=?",
                (
                    workflow.name, int(workflow.enabled), workflow.interval_minutes, int(workflow.run_on_start),
                    int(workflow.stop_on_attention),
                    json.dumps([step.model_dump(mode="json") for step in workflow.steps], sort_keys=True),
                    workflow.updated_at.isoformat(), workflow_id,
                ),
            )
        return workflow

    def delete(self, workflow_id: str) -> None:
        with self._database.transaction(write=True) as connection:
            result = connection.execute("DELETE FROM workflow_definitions WHERE workflow_id = ?", (workflow_id,))
            if result.rowcount == 0:
                raise WorkflowNotFound(f"Unknown workflow: {workflow_id}")

    def executions(self, workflow_id: str, *, limit: int = 20) -> list[WorkflowExecution]:
        with self._database.transaction() as connection:
            rows = connection.execute(
                "SELECT * FROM workflow_executions WHERE workflow_id=? ORDER BY started_at DESC LIMIT ?",
                (workflow_id, limit),
            ).fetchall()
        return [_execution(row) for row in rows]

    def active(self) -> list[WorkflowExecution]:
        terminal = tuple(status.value for status in (
            WorkflowExecutionStatus.COMPLETED,
            WorkflowExecutionStatus.ATTENTION_REQUIRED,
            WorkflowExecutionStatus.FAILED,
            WorkflowExecutionStatus.CANCELLED,
        ))
        placeholders = ",".join("?" for _ in terminal)
        with self._database.transaction() as connection:
            rows = connection.execute(
                f"SELECT * FROM workflow_executions WHERE status NOT IN ({placeholders}) ORDER BY started_at",
                terminal,
            ).fetchall()
        return [_execution(row) for row in rows]

    def begin(self, workflow_id: str) -> WorkflowExecution:
        execution = WorkflowExecution(
            workflow_run_id=f"workflow-run-{uuid4().hex}",
            workflow_id=workflow_id,
            status=WorkflowExecutionStatus.QUEUED,
            step_index=0,
            started_at=utc_now(),
        )
        try:
            self._write_execution(execution, insert=True)
        except sqlite3.IntegrityError as exc:
            raise WorkflowExecutionActive(
                f"Workflow {workflow_id} already has an active execution"
            ) from exc
        return execution

    def save(self, execution: WorkflowExecution) -> WorkflowExecution:
        self._write_execution(execution, insert=False)
        return execution

    def _write_execution(self, execution: WorkflowExecution, *, insert: bool) -> None:
        with self._database.transaction(write=True) as connection:
            values = (
                execution.workflow_run_id, execution.workflow_id, execution.status.value, execution.step_index,
                json.dumps(execution.fleet_run_ids), execution.attention_count, execution.error,
                execution.started_at.isoformat(), execution.finished_at.isoformat() if execution.finished_at else None,
            )
            if insert:
                connection.execute("INSERT INTO workflow_executions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", values)
            else:
                connection.execute(
                    "UPDATE workflow_executions SET status=?, step_index=?, fleet_run_ids_json=?, attention_count=?, error=?, finished_at=? WHERE workflow_run_id=?",
                    (
                        execution.status.value, execution.step_index, json.dumps(execution.fleet_run_ids),
                        execution.attention_count, execution.error,
                        execution.finished_at.isoformat() if execution.finished_at else None,
                        execution.workflow_run_id,
                    ),
                )


def _definition(row: sqlite3.Row) -> WorkflowDefinition:
    return WorkflowDefinition(
        workflow_id=row["workflow_id"], name=row["name"], enabled=bool(row["enabled"]),
        interval_minutes=row["interval_minutes"], run_on_start=bool(row["run_on_start"]),
        stop_on_attention=bool(row["stop_on_attention"]),
        steps=_STEPS.validate_python(json.loads(row["steps_json"])),
        created_at=datetime.fromisoformat(row["created_at"]), updated_at=datetime.fromisoformat(row["updated_at"]),
    )


def _execution(row: sqlite3.Row) -> WorkflowExecution:
    return WorkflowExecution(
        workflow_run_id=row["workflow_run_id"], workflow_id=row["workflow_id"],
        status=WorkflowExecutionStatus(row["status"]), step_index=int(row["step_index"]),
        fleet_run_ids=json.loads(row["fleet_run_ids_json"]), attention_count=int(row["attention_count"]),
        error=row["error"], started_at=datetime.fromisoformat(row["started_at"]),
        finished_at=datetime.fromisoformat(row["finished_at"]) if row["finished_at"] else None,
    )
