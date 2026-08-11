from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from uv_fleet.runtime.journal_view import JournalReadView


@dataclass(frozen=True, slots=True)
class JournalFileSignature:
    database_mtime_ns: int
    database_size: int
    wal_mtime_ns: int
    wal_size: int

    @classmethod
    def capture(cls, database_path: Path) -> "JournalFileSignature":
        database_stat = database_path.stat()
        wal_path = Path(f"{database_path}-wal")
        try:
            wal_stat = wal_path.stat()
            wal_size = wal_stat.st_size
            wal_mtime_ns = wal_stat.st_mtime_ns if wal_size else 0
        except FileNotFoundError:
            wal_mtime_ns = 0
            wal_size = 0
        return cls(
            database_mtime_ns=database_stat.st_mtime_ns,
            database_size=database_stat.st_size,
            wal_mtime_ns=wal_mtime_ns,
            wal_size=wal_size,
        )


@dataclass(frozen=True, slots=True)
class JournalCacheKey:
    revision: int
    fact_hash: str
    files: JournalFileSignature


class JournalReadCache:
    """One-process cache for already integrity-verified immutable Journal read cuts."""

    def __init__(self) -> None:
        self._key: JournalCacheKey | None = None
        self._view: JournalReadView | None = None

    def lookup(self, key: JournalCacheKey) -> JournalReadView | None:
        if key == self._key:
            return self._view
        return None

    def store(self, key: JournalCacheKey, view: JournalReadView) -> None:
        self._key = key
        self._view = view

    def invalidate(self) -> None:
        self._key = None
        self._view = None
