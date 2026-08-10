from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from enum import StrEnum

from uv_fleet.core.errors import JournalCorruption
from uv_fleet.core.models.operation import OperationReport
from uv_fleet.core.models.run import FleetRunEvent
from uv_fleet.runtime.journal_facts import (
    FleetOperationCommitted,
    JournalEntry,
    OperationCommitted,
    RunEventCommitted,
)

GENESIS_HASH = "0" * 64


class JournalFactKind(StrEnum):
    OPERATION = "OPERATION"
    RUN_EVENT = "RUN_EVENT"
    FLEET_OPERATION = "FLEET_OPERATION"


@dataclass(frozen=True, slots=True)
class EncodedJournalFact:
    kind: JournalFactKind
    report_json: str | None
    event_json: str | None


class JournalFactCodec:
    """Canonical serialization and integrity verification for durable journal facts."""

    @staticmethod
    def encode(
        *,
        report: OperationReport | None = None,
        event: FleetRunEvent | None = None,
    ) -> EncodedJournalFact:
        if report is not None and event is not None:
            kind = JournalFactKind.FLEET_OPERATION
        elif report is not None:
            kind = JournalFactKind.OPERATION
        elif event is not None:
            kind = JournalFactKind.RUN_EVENT
        else:
            raise JournalCorruption("Journal fact must contain an operation report, run event, or both")
        return EncodedJournalFact(
            kind=kind,
            report_json=_canonical_model_json(report) if report is not None else None,
            event_json=_canonical_model_json(event) if event is not None else None,
        )

    @staticmethod
    def hash_fact(
        *,
        previous_hash: str,
        session_id: str,
        encoded: EncodedJournalFact,
        committed_at: str,
    ) -> str:
        payload = json.dumps(
            {
                "previous_hash": previous_hash,
                "session_id": session_id,
                "kind": encoded.kind.value,
                "report_json": encoded.report_json,
                "event_json": encoded.event_json,
                "committed_at": committed_at,
            },
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    @staticmethod
    def decode(
        *,
        revision: int,
        session_id: str,
        kind: str,
        report_json: str | None,
        event_json: str | None,
        committed_at: str,
        previous_hash: str,
        fact_hash: str,
        expected_previous_hash: str,
    ) -> JournalEntry:
        if previous_hash != expected_previous_hash:
            raise JournalCorruption(
                f"Journal hash chain is broken before revision {revision}"
            )
        try:
            fact_kind = JournalFactKind(kind)
        except ValueError as exc:
            raise JournalCorruption(
                f"Unknown journal fact kind at revision {revision}: {kind}"
            ) from exc
        encoded = EncodedJournalFact(fact_kind, report_json, event_json)
        expected_hash = JournalFactCodec.hash_fact(
            previous_hash=previous_hash,
            session_id=session_id,
            encoded=encoded,
            committed_at=committed_at,
        )
        if fact_hash != expected_hash:
            raise JournalCorruption(
                f"Journal fact hash mismatch at revision {revision}"
            )
        try:
            report = (
                OperationReport.model_validate(json.loads(report_json))
                if report_json is not None
                else None
            )
            event = (
                FleetRunEvent.model_validate(json.loads(event_json))
                if event_json is not None
                else None
            )
        except (json.JSONDecodeError, ValueError) as exc:
            raise JournalCorruption(
                f"Journal payload is invalid at revision {revision}"
            ) from exc
        if fact_kind is JournalFactKind.OPERATION and report is not None and event is None:
            return OperationCommitted(revision, session_id, report)
        if fact_kind is JournalFactKind.RUN_EVENT and report is None and event is not None:
            return RunEventCommitted(revision, session_id, event)
        if fact_kind is JournalFactKind.FLEET_OPERATION and report is not None and event is not None:
            return FleetOperationCommitted(revision, session_id, report, event)
        raise JournalCorruption(
            f"Journal fact shape does not match kind at revision {revision}"
        )


def _canonical_model_json(model: OperationReport | FleetRunEvent) -> str:
    return json.dumps(
        model.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
