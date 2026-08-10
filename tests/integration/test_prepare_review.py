from __future__ import annotations

import subprocess
from pathlib import Path

from uv_fleet.core.models.enums import OperationAction, Verdict
from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.target import DependencyTarget
from uv_fleet.integrations.engine import EngineRunner


def git(repository: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", *args],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


def test_prepare_review_creates_local_branch_and_commit_without_push(
    tmp_path: Path,
    monkeypatch,
) -> None:
    repository = tmp_path / "api"
    repository.mkdir()
    git(repository, "init", "-b", "main")
    git(repository, "config", "user.email", "test@example.com")
    git(repository, "config", "user.name", "Test")
    (repository / "pyproject.toml").write_text(
        '[project]\nname="api"\nversion="0.1.0"\ndependencies=["httpx>=0.27"]\n',
        encoding="utf-8",
    )
    (repository / "uv.lock").write_text(
        'version = 1\n[[package]]\nname = "httpx"\nversion = "0.27.1"\n',
        encoding="utf-8",
    )
    git(repository, "add", ".")
    git(repository, "commit", "-m", "baseline")
    base_head = git(repository, "rev-parse", "HEAD")
    (repository / "uv.lock").write_text(
        'version = 1\n[[package]]\nname = "httpx"\nversion = "0.28.0"\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("UV_FLEET_DB", str(tmp_path / "state.db"))

    execution = EngineRunner(timeout_seconds=10).run(
        repository,
        OperationAction.PREPARE_REVIEW,
        fleet_run_id="fleet-review-test",
        target=DependencyTarget(package="httpx"),
    )

    report = execution.report
    assert report.repository_verdict is Verdict.UPDATED
    assert report.reason_code is ReasonCode.REVIEW_PREPARED
    assert report.target == DependencyTarget(package="httpx")
    assert report.git is not None
    assert report.git.branch is not None
    assert report.git.branch.startswith("chore/uv-fleet/httpx-")
    assert git(repository, "branch", "--show-current") == report.git.branch
    assert git(repository, "status", "--porcelain") == ""
    assert git(repository, "rev-parse", "HEAD") != base_head
    assert git(repository, "log", "-1", "--pretty=%s") == "chore(deps): update httpx"
    assert git(repository, "remote") == ""
