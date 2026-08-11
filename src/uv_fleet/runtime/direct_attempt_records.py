from __future__ import annotations

import sqlite3
from pathlib import Path

from pydantic import TypeAdapter

from uv_fleet.core.errors import DirectEffectQuarantined, OperationNotFound, StateConflict
from uv_fleet.core.models.direct_attempt import DirectOperationAttempt
from uv_fleet.core.models.provenance import RepositoryStateFingerprint
from uv_fleet.core.models.reconciliation import RepositoryReconciliation
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.time import utc_now
from uv_fleet.core.vocabulary import CommandSafety, DirectAttemptStatus, OperationAction
from uv_fleet.runtime.database import LocalDatabase

_TARGET_ADAPTER = TypeAdapter(OperationTarget)
_FINGERPRINT_ADAPTER = TypeAdapter(RepositoryStateFingerprint)
_RECONCILIATION_ADAPTER = TypeAdapter(RepositoryReconciliation)


class DirectAttemptRecords:
    """Private SQLite record/transition mechanics for the direct-attempt facade."""

    def __init__(self, database: LocalDatabase) -> None:
        self._database = database

    def get(self, operation_id: str) -> DirectOperationAttempt:
        with self._database.transaction() as connection:
            return self.current(connection, operation_id)

    def all(self) -> list[DirectOperationAttempt]:
        with self._database.transaction() as connection:
            rows = connection.execute(
                "SELECT * FROM direct_operation_attempts ORDER BY started_at DESC"
            ).fetchall()
        return [_attempt(row) for row in rows]

    def by_statuses(self, statuses: set[DirectAttemptStatus]) -> list[DirectOperationAttempt]:
        placeholders = ",".join("?" for _ in statuses)
        with self._database.transaction() as connection:
            rows = connection.execute(
                f"SELECT * FROM direct_operation_attempts WHERE status IN ({placeholders}) ORDER BY started_at",
                tuple(item.value for item in statuses),
            ).fetchall()
        return [_attempt(row) for row in rows]

    def current(self, connection: sqlite3.Connection, operation_id: str) -> DirectOperationAttempt:
        return _attempt(self._row(connection, operation_id))

    def transition_from(
        self,
        operation_id: str,
        *,
        allowed: set[DirectAttemptStatus],
        status: DirectAttemptStatus,
        note: str | None = None,
        allow_same: bool = False,
    ) -> DirectOperationAttempt:
        with self._database.transaction(write=True) as connection:
            current = self.current(connection, operation_id)
            if allow_same and current.status is status:
                return current
            if current.status not in allowed:
                raise StateConflict(
                    f"Direct attempt {operation_id} cannot transition from {current.status.value} to {status.value}"
                )
            return self.update(connection, current, status, note=note)

    def update(
        self,
        connection: sqlite3.Connection,
        current: DirectOperationAttempt,
        status: DirectAttemptStatus,
        *,
        note: str | None,
    ) -> DirectOperationAttempt:
        resolved_at = utc_now() if status not in {DirectAttemptStatus.CLAIMED, DirectAttemptStatus.EFFECT_STARTED, DirectAttemptStatus.RECONCILING} else None
        cursor = connection.execute(
            """
            UPDATE direct_operation_attempts
            SET status=?, resolved_at=?, note=?, state_revision=state_revision+1
            WHERE operation_id=? AND state_revision=?
            """,
            (
                status.value,
                resolved_at.isoformat() if resolved_at is not None else None,
                note,
                current.operation_id,
                current.state_revision,
            ),
        )
        if cursor.rowcount != 1:
            raise StateConflict(f"Direct attempt transition lost its compare-and-set: {current.operation_id}")
        return current.model_copy(
            update={
                "status": status,
                "resolved_at": resolved_at,
                "note": note,
                "state_revision": current.state_revision + 1,
            }
        )

    @staticmethod
    def assert_not_quarantined(connection: sqlite3.Connection, repository_id_value: str) -> None:
        quarantined = (
            DirectAttemptStatus.OUTCOME_UNKNOWN.value,
            DirectAttemptStatus.RECONCILING.value,
            DirectAttemptStatus.PARTIALLY_APPLIED.value,
            DirectAttemptStatus.INDETERMINATE.value,
        )
        placeholders = ",".join("?" for _ in quarantined)
        row = connection.execute(
            f"""
            SELECT operation_id FROM direct_operation_attempts
            WHERE repository_id=? AND status IN ({placeholders}) AND safety<>?
            ORDER BY started_at DESC LIMIT 1
            """,
            (repository_id_value, *quarantined, CommandSafety.READ_ONLY.value),
        ).fetchone()
        if row is not None:
            raise DirectEffectQuarantined(
                "Repository has an unresolved direct effect attempt; reconcile and inspect "
                f"operation {row['operation_id']} before starting another direct operation"
            )

    @staticmethod
    def _row(connection: sqlite3.Connection, operation_id: str) -> sqlite3.Row:
        row = connection.execute(
            "SELECT * FROM direct_operation_attempts WHERE operation_id=?",
            (operation_id,),
        ).fetchone()
        if row is None:
            raise OperationNotFound(f"Unknown direct operation attempt: {operation_id}")
        return row


def _attempt(row: sqlite3.Row) -> DirectOperationAttempt:
    target_json = row["target_json"]
    baseline_json = row["baseline_json"]
    reconciliation_json = row["reconciliation_json"]
    target = _TARGET_ADAPTER.validate_json(target_json) if target_json else None
    baseline = _FINGERPRINT_ADAPTER.validate_json(baseline_json)
    reconciliation = _RECONCILIATION_ADAPTER.validate_json(reconciliation_json) if reconciliation_json else None
    return DirectOperationAttempt(
        operation_id=row["operation_id"],
        repository_id=row["repository_id"],
        repository_path=Path(row["repository_path"]),
        action=OperationAction(row["action"]),
        target=target,
        safety=CommandSafety(row["safety"]),
        status=DirectAttemptStatus(row["status"]),
        baseline=baseline,
        reconciliation=reconciliation,
        state_revision=int(row["state_revision"]),
        started_at=row["started_at"],
        resolved_at=row["resolved_at"] if row["resolved_at"] else None,
        note=row["note"],
    )
