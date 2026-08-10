from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from uv_fleet.core.models.enums import GitBranchState
from uv_fleet.core.models.operation import DependencyChange, GitResult, ReadinessChecks

ROOT = Path(__file__).resolve().parents[2]
INSPECTOR = ROOT / "src" / "uv_fleet" / "engine" / "uv-fleet-inspect.py"


def run_inspector(*args: str) -> dict[str, object]:
    completed = subprocess.run(
        [sys.executable, "-S", str(INSPECTOR), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(completed.stdout)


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


def test_project_inspector_uses_null_for_absent_metadata(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "example"\nversion = "0.1.0"\n',
        encoding="utf-8",
    )

    payload = run_inspector("project-info", "--repo", str(tmp_path))

    assert payload["requires_python"] is None
    assert payload["python_pin"] is None
    assert payload["uv_required_version"] is None
    assert payload["exclude_newer"] is None
    assert "python_pin_source" not in payload


def test_pylock_diff_uses_null_for_added_and_removed_sides(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "example"\nversion = "0.1.0"\ndependencies = ["addedpkg"]\n',
        encoding="utf-8",
    )
    before = tmp_path / "before.toml"
    after = tmp_path / "after.toml"
    before.write_text(
        'lock-version = "1.0"\n\n[[packages]]\nname = "removedpkg"\nversion = "1.0.0"\n',
        encoding="utf-8",
    )
    after.write_text(
        'lock-version = "1.0"\n\n[[packages]]\nname = "addedpkg"\nversion = "2.0.0"\n',
        encoding="utf-8",
    )

    payload = run_inspector("diff", "--repo", str(tmp_path), "--before", str(before), "--after", str(after))
    changes = {item["name"]: item for item in payload["changes"]}

    assert changes["addedpkg"]["before"] is None
    assert changes["addedpkg"]["after"] == "2.0.0"
    assert changes["addedpkg"]["changes"] == ["ADDED"]
    assert changes["removedpkg"]["before"] == "1.0.0"
    assert changes["removedpkg"]["after"] is None
    assert changes["removedpkg"]["changes"] == ["REMOVED"]
