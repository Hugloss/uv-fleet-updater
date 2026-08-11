from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

from uv_fleet.runtime.exclusions import (
    DEFAULT_REASON,
    delete_exclusion,
    read_exclusions,
    write_exclusion,
)
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.durable_revision import read_durable_revision
from uv_fleet.runtime.journal import Journal
from uv_fleet.runtime.journal_view import JournalReadView
from uv_fleet.runtime.scope_mutation_guard import DurableScopeMutationGuard


@dataclass(frozen=True, slots=True)
class LocalStateReadView:
    """One transactional Fleet-state cut over locations, exclusions, and Journal facts."""

    durable_revision: int
    locations: tuple[Path, ...]
    exclusions: Mapping[str, Mapping[str, str]]
    journal: JournalReadView


class LocalState:
    """Single SQLite-backed persistence boundary for locations, scope, and journal facts."""

    def __init__(
        self,
        database: LocalDatabase,
        *,
        journal: Journal | None = None,
        mutation_guard: DurableScopeMutationGuard | None = None,
    ) -> None:
        self.database = database
        self.journal = journal or Journal(database)
        self._mutation_guard = mutation_guard or DurableScopeMutationGuard.for_database(
            database, self.journal
        )

    def read_view(self) -> LocalStateReadView:
        with self.database.transaction() as connection:
            return self.read_view_in(connection)

    def read_view_in(
        self,
        connection: sqlite3.Connection,
        *,
        journal: JournalReadView | None = None,
    ) -> LocalStateReadView:
        """Read Fleet scope and Journal facts from an existing durable transaction."""
        durable_revision = read_durable_revision(connection)
        locations = tuple(self._locations(connection))
        exclusions = {
            record["path"]: MappingProxyType(
                {"reason": record["reason"], "excluded_at": record["excluded_at"]}
            )
            for record in read_exclusions(connection)
        }
        captured_journal = journal or self.journal.read_view_from_connection(connection)
        return LocalStateReadView(
            durable_revision=durable_revision,
            locations=locations,
            exclusions=MappingProxyType(exclusions),
            journal=captured_journal,
        )

    def add_location(self, path: Path) -> list[Path]:
        resolved = path.expanduser().resolve()
        with self.database.transaction(write=True) as connection:
            self._mutation_guard.require_idle(connection)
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
            self._mutation_guard.require_idle(connection)
            connection.execute("DELETE FROM locations WHERE path = ?", (str(resolved),))
            return self._locations(connection)

    def exclude(self, repository: Path | str, reason: str = DEFAULT_REASON) -> dict[str, str]:
        with self.database.transaction(write=True) as connection:
            self._mutation_guard.require_idle(connection)
            return write_exclusion(connection, repository, reason)

    def include(self, repository: Path | str) -> bool:
        with self.database.transaction(write=True) as connection:
            self._mutation_guard.require_idle(connection)
            return delete_exclusion(connection, repository)

    def exclusions(self) -> list[dict[str, str]]:
        with self.database.transaction() as connection:
            return read_exclusions(connection)

    @staticmethod
    def _locations(connection: sqlite3.Connection) -> list[Path]:
        rows = connection.execute("SELECT path FROM locations ORDER BY position").fetchall()
        return [Path(str(row[0])) for row in rows]

