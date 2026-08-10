from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from uv_fleet.core.models.enums import OperationAction, PolicySource, ResolutionStrategy
from uv_fleet.integrations.engine import EngineRunner


def git(repository: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repository, check=True, capture_output=True, text=True)


def test_init_report_binds_effective_policy_and_sources(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository = tmp_path / "repo"
    repository.mkdir()
    git(repository, "init", "-q", "-b", "main")
    git(repository, "config", "user.email", "test@example.com")
    git(repository, "config", "user.name", "Test")
    (repository / "pyproject.toml").write_text(
        '''[project]\nname = "demo"\nversion = "0.1.0"\nrequires-python = ">=3.12"\n\n[tool.uv]\nresolution = "lowest-direct"\nprerelease = "allow"\nrequired-version = ">=0.10.0"\n''',
        encoding="utf-8",
    )
    (repository / "uv.lock").write_text('version = 1\nrevision = 3\nrequires-python = ">=3.12"\n', encoding="utf-8")
    git(repository, "add", "pyproject.toml", "uv.lock")
    git(repository, "commit", "-qm", "initial")

    monkeypatch.setenv("UV_FLEET_REQUIRE_REMOTE", "false")
    monkeypatch.setenv("UV_RESOLUTION", "highest")
    monkeypatch.delenv("UV_FLEET_RESOLUTION", raising=False)
    monkeypatch.delenv("UV_PRERELEASE", raising=False)
    monkeypatch.delenv("UV_FLEET_PRERELEASE", raising=False)

    report = EngineRunner(timeout_seconds=10).run(repository, OperationAction.INIT).report

    assert report.policy is not None
    assert report.provenance.policy_id == report.policy.policy_id
    assert report.policy.values.resolution is ResolutionStrategy.HIGHEST
    assert report.policy.sources.resolution is PolicySource.UV_ENVIRONMENT
    assert report.policy.sources.prerelease is PolicySource.PROJECT
    assert report.policy.sources.uv_required_version is PolicySource.PROJECT
    assert report.policy.values.require_remote is False
