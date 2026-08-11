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
    journal.admit_run(
        "fleet-integrity",
        OperationAction.PLAN,
        [RepositoryIdentity(name="repo", path=tmp_path / "repo")],
    )
    journal.start_run("fleet-integrity")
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


def test_cached_read_view_revalidates_after_external_sqlite_change(tmp_path: Path) -> None:
    from uv_fleet.core.errors import JournalCorruption
    from uv_fleet.core.models.explanation import ReasonCode
    from uv_fleet.core.models.operation import OperationReport
    from uv_fleet.core.models.provenance import create_operation_provenance
    from uv_fleet.core.models.repository import RepositoryIdentity
    from uv_fleet.core.vocabulary import ExecutionStatus, OperationAction, Verdict
    from uv_fleet.runtime.database import LocalDatabase
    from uv_fleet.runtime.journal import Journal

    database = LocalDatabase(tmp_path / "cached-integrity.db")
    journal = Journal(database)
    identity = RepositoryIdentity(name="api", path=tmp_path / "api")
    report = OperationReport(
        action=OperationAction.INIT,
        provenance=create_operation_provenance(identity, operation_id="op-cache-integrity"),
        repository=identity,
        execution_status=ExecutionStatus.COMPLETED,
        repository_verdict=Verdict.READY,
        reason_code=ReasonCode.READY,
    )
    journal.commit_operation(report)
    assert journal.read_view().revision == 1

    with database.transaction(write=True, revisioned=False) as connection:
        connection.execute(
            "UPDATE journal_entries SET report_json = replace(report_json, 'READY', 'FAILED') WHERE revision = 1"
        )

    with pytest.raises(JournalCorruption):
        journal.read_view()
