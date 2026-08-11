from __future__ import annotations

from dataclasses import dataclass

from uv_fleet.core.models.operation import OperationReport
from uv_fleet.core.models.run import FleetRunEvent


@dataclass(frozen=True, slots=True)
class OperationCommitted:
    revision: int
    session_id: str
    report: OperationReport


@dataclass(frozen=True, slots=True)
class RunEventCommitted:
    revision: int
    session_id: str
    event: FleetRunEvent


@dataclass(frozen=True, slots=True)
class FleetOperationCommitted:
    """One atomic durable fact: operation report + accepting completion event."""

    revision: int
    session_id: str
    report: OperationReport
    event: FleetRunEvent


OperationFact = OperationCommitted | FleetOperationCommitted
JournalEntry = OperationFact | RunEventCommitted
