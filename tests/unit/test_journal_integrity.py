from pathlib import Path

import pytest

from uv_fleet.core.errors import JournalCorruption
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.vocabulary import OperationAction
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.journal import Journal


def _journal_with_two_facts(tmp_path: Path) -> tuple[LocalDatabase, Journal]:
    database = LocalDatabase(tmp_path / "journal-integrity.db")
    journal = Journal(database)
    journal.create_run("fleet-integrity", OperationAction.PLAN)
    journal.capture_targets(
        "fleet-integrity",
        [RepositoryIdentity(name="repo", path=tmp_path / "repo")],
    )
    return database, journal


def test_journal_detects_tampered_payload_before_projection(tmp_path: Path) -> None:
    database, journal = _journal_with_two_facts(tmp_path)
    with database.transaction(write=True, revisioned=False) as connection:
        connection.execute(
            "UPDATE journal_entries SET event_json = ? WHERE revision = 1",
            ('{"tampered":true}',),
        )

    with pytest.raises(JournalCorruption):
        journal.read_view()


def test_journal_detects_broken_hash_chain_before_projection(tmp_path: Path) -> None:
    database, journal = _journal_with_two_facts(tmp_path)
    with database.transaction(write=True, revisioned=False) as connection:
        connection.execute(
            "UPDATE journal_entries SET previous_hash = ? WHERE revision = 2",
            ("f" * 64,),
        )

    with pytest.raises(JournalCorruption):
        journal.read_view()
