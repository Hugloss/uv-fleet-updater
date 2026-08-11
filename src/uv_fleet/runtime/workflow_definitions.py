from __future__ import annotations

import json
import sqlite3
from uuid import uuid4

from pydantic import TypeAdapter

from uv_fleet.core.errors import WorkflowNotFound
from uv_fleet.core.models.workflow import WorkflowCreate, WorkflowDefinition, WorkflowStep
from uv_fleet.core.time import utc_now
from uv_fleet.runtime.database import LocalDatabase

_STEPS = TypeAdapter(list[WorkflowStep])


class WorkflowDefinitionStore:
    """SQLite owner for saved workflow definitions only."""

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
                _definition_values(workflow),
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
                    workflow.name,
                    int(workflow.enabled),
                    workflow.interval_minutes,
                    int(workflow.run_on_start),
                    int(workflow.stop_on_attention),
                    _steps_json(workflow.steps),
                    workflow.updated_at.isoformat(),
                    workflow_id,
                ),
            )
        return workflow

    def delete(self, workflow_id: str) -> None:
        with self._database.transaction(write=True) as connection:
            result = connection.execute("DELETE FROM workflow_definitions WHERE workflow_id = ?", (workflow_id,))
            if result.rowcount == 0:
                raise WorkflowNotFound(f"Unknown workflow: {workflow_id}")


def _definition_values(workflow: WorkflowDefinition) -> tuple[object, ...]:
    return (
        workflow.workflow_id,
        workflow.name,
        int(workflow.enabled),
        workflow.interval_minutes,
        int(workflow.run_on_start),
        int(workflow.stop_on_attention),
        _steps_json(workflow.steps),
        workflow.created_at.isoformat(),
        workflow.updated_at.isoformat(),
    )


def _steps_json(steps: list[WorkflowStep]) -> str:
    return json.dumps([step.model_dump(mode="json") for step in steps], sort_keys=True)


def _definition(row: sqlite3.Row) -> WorkflowDefinition:
    return WorkflowDefinition(
        workflow_id=row["workflow_id"],
        name=row["name"],
        enabled=bool(row["enabled"]),
        interval_minutes=row["interval_minutes"],
        run_on_start=bool(row["run_on_start"]),
        stop_on_attention=bool(row["stop_on_attention"]),
        steps=_STEPS.validate_python(json.loads(row["steps_json"])),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )
