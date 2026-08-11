from __future__ import annotations

import sqlite3
from pathlib import Path

from uv_fleet.core.effect_attempts import status_for_reconciliation
from uv_fleet.core.errors import StateConflict
from uv_fleet.core.identity import new_operation_id, repository_id
from uv_fleet.core.models.direct_attempt import DirectOperationAttempt
from uv_fleet.core.models.provenance import RepositoryStateFingerprint
from uv_fleet.core.models.reconciliation import RepositoryReconciliation
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.time import utc_now
from uv_fleet.core.vocabulary import CommandSafety, EffectAttemptStatus, OperationAction, ReconciliationOutcome
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.direct_attempt_records import DirectAttemptRecords


class DirectOperationAttemptStore:
    """SQLite coordination ledger for pre-effect direct-operation claims and reconciliation."""

    def __init__(self, database: LocalDatabase) -> None:
        self._database = database
        self._records = DirectAttemptRecords(database)

    def begin(
        self,
        repository: Path,
        action: OperationAction,
        *,
        target: OperationTarget | None,
        safety: CommandSafety,
        baseline: RepositoryStateFingerprint,
    ) -> DirectOperationAttempt:
        resolved = repository.expanduser().resolve()
        attempt = DirectOperationAttempt(
            operation_id=new_operation_id(),
            repository_id=repository_id(resolved),
            repository_path=resolved,
            action=action,
            target=target,
            safety=safety,
            status=EffectAttemptStatus.CLAIMED,
            baseline=baseline,
            started_at=utc_now(),
        )
        with self._database.transaction(write=True) as connection:
            if safety is not CommandSafety.READ_ONLY:
                self._records.assert_not_quarantined(connection, attempt.repository_id)
            connection.execute(
                """
                INSERT INTO direct_operation_attempts(
                    operation_id, repository_id, repository_path, action, target_json,
                    safety, status, baseline_json, reconciliation_json, record_version,
                    started_at, resolved_at, note
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, 0, ?, NULL, NULL)
                """,
                (
                    attempt.operation_id,
                    attempt.repository_id,
                    str(attempt.repository_path),
                    attempt.action.value,
                    attempt.target.model_dump_json() if attempt.target is not None else None,
                    attempt.safety.value,
                    attempt.status.value,
                    baseline.model_dump_json() if baseline is not None else None,
                    attempt.started_at.isoformat(),
                ),
            )
        return attempt

    def complete(self, operation_id: str) -> DirectOperationAttempt:
        return self._transition_from(
            operation_id,
            status=EffectAttemptStatus.COMPLETED,
            allow_same=True,
        )

    def mark_unknown(self, operation_id: str, *, note: str | None = None) -> DirectOperationAttempt:
        return self._transition_from(
            operation_id,
            status=EffectAttemptStatus.OUTCOME_UNKNOWN,
            note=note,
            allow_same=True,
        )

    def start_effect(self, operation_id: str) -> DirectOperationAttempt:
        return self._transition_from(
            operation_id,
            status=EffectAttemptStatus.EFFECT_STARTED,
            allow_same=True,
        )

    def confirm_not_applied(self, operation_id: str, *, note: str) -> DirectOperationAttempt:
        return self._transition_from(
            operation_id,
            status=EffectAttemptStatus.CONFIRMED_NOT_APPLIED,
            note=note,
            allow_same=True,
        )

    def begin_reconciliation(self, operation_id: str) -> DirectOperationAttempt:
        return self._transition_from(
            operation_id,
            status=EffectAttemptStatus.RECONCILING,
            allow_same=True,
        )

    def finish_reconciliation(
        self,
        operation_id: str,
        result: RepositoryReconciliation,
        *,
        expected_revision: int,
    ) -> DirectOperationAttempt:
        status = status_for_reconciliation(result.outcome)
        resolved_at = utc_now()
        with self._database.transaction(write=True) as connection:
            current = self._records.current(connection, operation_id)
            if current.status is not EffectAttemptStatus.RECONCILING:
                raise StateConflict(f"Direct attempt is not reconciling: {operation_id}")
            if current.record_version != expected_revision:
                raise StateConflict(f"Direct attempt reconciliation is stale: {operation_id}")
            cursor = connection.execute(
                """
                UPDATE direct_operation_attempts
                SET status=?, reconciliation_json=?, record_version=record_version+1,
                    resolved_at=?, note=?
                WHERE operation_id=? AND record_version=? AND status=?
                """,
                (
                    status.value,
                    result.model_dump_json(),
                    resolved_at.isoformat(),
                    result.reason,
                    operation_id,
                    expected_revision,
                    EffectAttemptStatus.RECONCILING.value,
                ),
            )
            if cursor.rowcount != 1:
                raise StateConflict(f"Direct attempt reconciliation lost its compare-and-set: {operation_id}")
            return current.model_copy(
                update={
                    "status": status,
                    "reconciliation": result,
                    "record_version": current.record_version + 1,
                    "resolved_at": resolved_at,
                    "note": result.reason,
                }
            )

    def acknowledge(self, operation_id: str, *, note: str | None = None) -> DirectOperationAttempt:
        with self._database.transaction(write=True) as connection:
            current = self._records.current(connection, operation_id)
            if current.status is EffectAttemptStatus.ACKNOWLEDGED:
                return current
            if current.status not in {
                EffectAttemptStatus.PARTIALLY_APPLIED,
                EffectAttemptStatus.INDETERMINATE,
            }:
                raise StateConflict(
                    f"Direct attempt is not awaiting operator acknowledgement: {operation_id}"
                )
            return self._records.update(
                connection, current, EffectAttemptStatus.ACKNOWLEDGED, note=note
            )

    def get(self, operation_id: str) -> DirectOperationAttempt:
        return self._records.get(operation_id)

    def claimed(self) -> list[DirectOperationAttempt]:
        return self._records.by_statuses({EffectAttemptStatus.CLAIMED})

    def unresolved(self) -> list[DirectOperationAttempt]:
        return self._records.by_statuses({
            EffectAttemptStatus.OUTCOME_UNKNOWN, EffectAttemptStatus.RECONCILING,
            EffectAttemptStatus.PARTIALLY_APPLIED, EffectAttemptStatus.INDETERMINATE,
        })

    def recovery_candidates(self) -> list[DirectOperationAttempt]:
        return self._records.by_statuses({
            EffectAttemptStatus.CLAIMED, EffectAttemptStatus.EFFECT_STARTED, EffectAttemptStatus.OUTCOME_UNKNOWN,
            EffectAttemptStatus.RECONCILING, EffectAttemptStatus.PARTIALLY_APPLIED,
            EffectAttemptStatus.INDETERMINATE,
        })

    def all(self) -> list[DirectOperationAttempt]:
        return self._records.all()

    def all_in(self, connection: sqlite3.Connection) -> list[DirectOperationAttempt]:
        """Read attempts inside a caller-owned safety transaction."""
        return self._records.all_in(connection)

    def _transition_from(
        self,
        operation_id: str,
        *,
        status: EffectAttemptStatus,
        note: str | None = None,
        allow_same: bool = False,
    ) -> DirectOperationAttempt:
        return self._records.transition_from(
            operation_id, status=status, note=note, allow_same=allow_same
        )

