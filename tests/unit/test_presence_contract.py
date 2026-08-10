from __future__ import annotations

from pathlib import Path

from uv_fleet.core.models.operation import DependencyChange, GitResult, ReadinessChecks
from uv_fleet.core.vocabulary import GitBranchState
from uv_fleet.engine.project import project_python, read_pyproject


def test_absent_git_values_are_null_with_typed_branch_state() -> None:
    readiness = ReadinessChecks()
    assert readiness.branch is None
    assert readiness.default_branch is None
    assert readiness.remote_name is None
    assert readiness.branch_state is GitBranchState.NOT_CHECKED

    detached = GitResult(branch_state=GitBranchState.DETACHED, branch=None)
    assert detached.branch is None
    assert detached.branch_state is GitBranchState.DETACHED


def test_dependency_change_absence_uses_null() -> None:
    added = DependencyChange(
        name="example",
        dependency_kind="direct",
        before=None,
        after="2.0.0",
        changes=["ADDED"],
    )
    assert added.before is None
    assert added.after == "2.0.0"


def test_native_project_reader_uses_none_for_absent_python_metadata(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "example"\nversion = "0.1.0"\n',
        encoding="utf-8",
    )

    requires, pin = project_python(tmp_path)
    assert requires is None
    assert pin is None
    assert read_pyproject(tmp_path)["project"]["name"] == "example"
