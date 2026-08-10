from datetime import datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from uv_fleet.core.identity import repository_id, stable_id
from uv_fleet.core.models.enums import GitBranchState, WorktreeState
from uv_fleet.core.models.provenance import OperationProvenance, RepositoryStateFingerprint
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.time import utc_now


def state_id() -> str:
    return stable_id(
        "state",
        {
            "head_sha": None,
            "branch_state": GitBranchState.UNAVAILABLE.value,
            "branch": None,
            "worktree_state": WorktreeState.NOT_GIT.value,
            "pyproject_sha256": None,
            "uv_lock_sha256": None,
        },
    )


def test_repository_identity_is_stable_for_same_canonical_path(tmp_path: Path) -> None:
    repository = tmp_path / "repos" / "api"
    repository.mkdir(parents=True)

    first = RepositoryIdentity(name="api", path=repository)
    second = RepositoryIdentity(name="different-display-name", path=repository / ".." / "api")

    assert first.repository_id == second.repository_id == repository_id(repository)
    assert first.repository_id.startswith("repo-")


def test_repository_identity_rejects_noncanonical_explicit_id(tmp_path: Path) -> None:
    repository = tmp_path / "repo"
    repository.mkdir()

    with pytest.raises(ValidationError, match="repository_id must match its canonical path"):
        RepositoryIdentity(repository_id="repo-wrong", name="repo", path=repository)


def test_operation_provenance_rejects_naive_timestamps() -> None:
    with pytest.raises(ValidationError):
        OperationProvenance(
            operation_id="op-test",
            fleet_run_id=None,
            started_at=datetime(2026, 8, 9, 10, 0, 0),
            finished_at=utc_now(),
            repository_id="repo-test",
        )


def test_operation_provenance_requires_fingerprint_inside_operation_interval() -> None:
    started = utc_now()
    fingerprint = RepositoryStateFingerprint(
        state_id=state_id(),
        captured_at=started,
        head_sha=None,
        branch_state=GitBranchState.UNAVAILABLE,
        branch=None,
        worktree_state=WorktreeState.NOT_GIT,
        pyproject_sha256=None,
        uv_lock_sha256=None,
    )
    finished = utc_now()
    provenance = OperationProvenance(
        operation_id="op-test",
        fleet_run_id="fleet-test",
        started_at=started,
        finished_at=finished,
        repository_id="repo-test",
        before=fingerprint,
        after=fingerprint,
    )

    assert provenance.before is not None
    assert provenance.before.state_id == state_id()


def test_operation_provenance_rejects_fingerprint_after_finish() -> None:
    started = utc_now()
    finished = utc_now()
    later = finished.replace(microsecond=min(finished.microsecond + 1, 999999))
    if later == finished:
        from datetime import timedelta
        later = finished + timedelta(microseconds=1)
    fingerprint = RepositoryStateFingerprint(
        state_id=state_id(),
        captured_at=later,
        head_sha=None,
        branch_state=GitBranchState.UNAVAILABLE,
        branch=None,
        worktree_state=WorktreeState.NOT_GIT,
        pyproject_sha256=None,
        uv_lock_sha256=None,
    )
    with pytest.raises(ValidationError):
        OperationProvenance(
            operation_id="op-test",
            fleet_run_id="fleet-test",
            started_at=started,
            finished_at=finished,
            repository_id="repo-test",
            after=fingerprint,
        )


def test_repository_fingerprint_rejects_noncanonical_state_id() -> None:
    with pytest.raises(ValidationError):
        RepositoryStateFingerprint(
            state_id="state-wrong",
            captured_at=utc_now(),
            head_sha=None,
            branch_state=GitBranchState.UNAVAILABLE,
            branch=None,
            worktree_state=WorktreeState.NOT_GIT,
            pyproject_sha256=None,
            uv_lock_sha256=None,
        )
