from __future__ import annotations

import sqlite3

from uv_fleet.core.models.operation import OperationReport
from uv_fleet.core.models.run import FleetRunEvent
from uv_fleet.core.time import utc_now
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.journal_cache import JournalCacheKey, JournalFileSignature, JournalReadCache
from uv_fleet.runtime.journal_codec import GENESIS_HASH, JournalFactCodec
from uv_fleet.runtime.journal_facts import JournalEntry
from uv_fleet.runtime.journal_view import JournalReadView


class JournalFactStore:
    """Owns Journal SQLite rows, hash-chain integrity and disposable read-view caching."""

    def __init__(self, database: LocalDatabase) -> None:
        self._database = database
        self._read_cache = JournalReadCache()

    def read_view(self, connection: sqlite3.Connection) -> JournalReadView:
        key = self._cache_key(connection)
        cached = self._read_cache.lookup(key)
        if cached is not None:
            return cached
        view = JournalReadView.from_entries(tuple(self.load_entries(connection)), self._database.session_id)
        self._read_cache.store(key, view)
        return view

    def load_entries(self, connection: sqlite3.Connection) -> list[JournalEntry]:
        rows = connection.execute(
            """
            SELECT revision, session_id, kind, report_json, event_json,
                   committed_at, previous_hash, fact_hash
            FROM journal_entries
            ORDER BY revision
            """
        ).fetchall()
        result: list[JournalEntry] = []
        expected_previous_hash = GENESIS_HASH
        for row in rows:
            fact_hash = str(row["fact_hash"])
            result.append(
                JournalFactCodec.decode(
                    revision=int(row["revision"]),
                    session_id=str(row["session_id"]),
                    kind=str(row["kind"]),
                    report_json=str(row["report_json"]) if row["report_json"] is not None else None,
                    event_json=str(row["event_json"]) if row["event_json"] is not None else None,
                    committed_at=str(row["committed_at"]),
                    previous_hash=str(row["previous_hash"]),
                    fact_hash=fact_hash,
                    expected_previous_hash=expected_previous_hash,
                )
            )
            expected_previous_hash = fact_hash
        return result

    def append(
        self,
        connection: sqlite3.Connection,
        *,
        report: OperationReport | None = None,
        event: FleetRunEvent | None = None,
    ) -> None:
        encoded = JournalFactCodec.encode(report=report, event=event)
        row = connection.execute(
            "SELECT fact_hash FROM journal_entries ORDER BY revision DESC LIMIT 1"
        ).fetchone()
        previous_hash = str(row["fact_hash"]) if row is not None else GENESIS_HASH
        committed_at = utc_now().isoformat()
        fact_hash = JournalFactCodec.hash_fact(
            previous_hash=previous_hash,
            session_id=self._database.session_id,
            encoded=encoded,
            committed_at=committed_at,
        )
        connection.execute(
            """
            INSERT INTO journal_entries(
                session_id, kind, report_json, event_json, committed_at, previous_hash, fact_hash
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                self._database.session_id,
                encoded.kind.value,
                encoded.report_json,
                encoded.event_json,
                committed_at,
                previous_hash,
                fact_hash,
            ),
        )
        self._read_cache.invalidate()

    def _cache_key(self, connection: sqlite3.Connection) -> JournalCacheKey:
        row = connection.execute(
            "SELECT revision, fact_hash FROM journal_entries ORDER BY revision DESC LIMIT 1"
        ).fetchone()
        return JournalCacheKey(
            revision=int(row["revision"]) if row is not None else 0,
            fact_hash=str(row["fact_hash"]) if row is not None else "",
            files=JournalFileSignature.capture(self._database.path),
        )
