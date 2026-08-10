from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

from uv_fleet.core.errors import DurableStateBusy
from uv_fleet.core.vocabulary import FleetRunStatus
from uv_fleet.runtime.exclusions import (
    DEFAULT_REASON,
    delete_exclusion,
    read_exclusions,
    read_state_revision,
    write_exclusion,
)
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.execution import ExecutionCoordinator
from uv_fleet.runtime.journal import Journal, read_journal_view
from uv_fleet.runtime.journal_view import JournalReadView


@dataclass(frozen=True, slots=True)
class LocalStateReadView:
    """One transactionally consistent cut over every durable application fact."""

    state_revision: int
    locations: tuple[Path, ...]
    exclusions: Mapping[str, Mapping[str, str]]
    journal: JournalReadView


class LocalState:
    """Single SQLite-backed persistence boundary for locations, scope, and journal facts."""

    def __init__(self, database: LocalDatabase) -> None:
        self.database = database
        self.journal = Journal(database)

    def recover_interrupted_run(self) -> None:
        active = self.journal.active_run()
        if active is None:
            return
        if ExecutionCoordinator.for_database(self.database).has_active_fleet(active.fleet_run_id):
            return
        if active.status is FleetRunStatus.CANCELLING:
            self.journal.cancel_run(active.fleet_run_id)
            return
        self.journal.fail_run(
            active.fleet_run_id,
            "Application restarted before the fleet run reached a terminal state",
        )

    def read_view(self) -> LocalStateReadView:
        with self.database.transaction() as connection:
            state_revision = read_state_revision(connection)
            locations = tuple(self._locations(connection))
            exclusions = {
                record["path"]: MappingProxyType(
                    {"reason": record["reason"], "excluded_at": record["excluded_at"]}
                )
                for record in read_exclusions(connection)
            }
            journal = read_journal_view(connection, self.database.session_id)
            return LocalStateReadView(
                state_revision=state_revision,
                locations=locations,
                exclusions=MappingProxyType(exclusions),
                journal=journal,
            )

    def add_location(self, path: Path) -> list[Path]:
        resolved = path.expanduser().resolve()
        with self.database.transaction(write=True) as connection:
            self._require_idle(connection)
            position = int(
                connection.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM locations").fetchone()[0]
            )
            connection.execute(
                "INSERT OR IGNORE INTO locations(path, position, added_at) VALUES (?, ?, ?)",
                (str(resolved), position, datetime.now(UTC).isoformat(timespec="seconds")),
            )
            return self._locations(connection)

    def remove_location(self, path: Path) -> list[Path]:
        resolved = path.expanduser().resolve()
        with self.database.transaction(write=True) as connection:
            self._require_idle(connection)
            connection.execute("DELETE FROM locations WHERE path = ?", (str(resolved),))
            return self._locations(connection)

    def exclude(self, repository: Path | str, reason: str = DEFAULT_REASON) -> dict[str, str]:
        with self.database.transaction(write=True) as connection:
            self._require_idle(connection)
            return write_exclusion(connection, repository, reason)

    def include(self, repository: Path | str) -> bool:
        with self.database.transaction(write=True) as connection:
            self._require_idle(connection)
            return delete_exclusion(connection, repository)

    def exclusions(self) -> list[dict[str, str]]:
        with self.database.transaction() as connection:
            return read_exclusions(connection)

    @staticmethod
    def _locations(connection: sqlite3.Connection) -> list[Path]:
        rows = connection.execute("SELECT path FROM locations ORDER BY position").fetchall()
        return [Path(str(row[0])) for row in rows]

    def _require_idle(self, connection: sqlite3.Connection) -> None:
        ExecutionCoordinator.for_database(self.database).assert_idle(connection)
        active = read_journal_view(connection, self.database.session_id).active_run()
        if active is not None:
            raise DurableStateBusy(
                f"Cannot change durable fleet state while run {active.fleet_run_id} is active"
            )
