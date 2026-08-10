from __future__ import annotations

import json
import subprocess
from pathlib import Path

from uv_fleet.core.vocabulary import FleetVerdict, ReadinessState, Verdict
from uv_fleet.core.models.explanation import AutoFixAction, OperationPhase, ReasonCode
from uv_fleet.core.policy import OPERATION_SCHEMA_VERSION

ROOT = Path(__file__).resolve().parents[2]
VOCABULARY_PATH = ROOT / "src" / "uv_fleet" / "engine" / "generated" / "state-vocabulary.json"
REPORTER_PATH = ROOT / "src" / "uv_fleet" / "engine" / "uv-fleet-report.py"


def vocabulary() -> dict[str, object]:
    return json.loads(VOCABULARY_PATH.read_text(encoding="utf-8"))


def test_state_vocabulary_uses_member_names_and_canonical_values() -> None:
    payload = vocabulary()
    enums = payload["enums"]

    assert payload["operation_schema_version"] == OPERATION_SCHEMA_VERSION
    assert enums["Verdict"]["MANUAL_ACTION_REQUIRED"] == Verdict.MANUAL_ACTION_REQUIRED.value
    assert enums["FleetVerdict"]["READY_WITH_EXCLUSIONS"] == FleetVerdict.READY_WITH_EXCLUSIONS.value
    assert enums["ReadinessState"]["READY"] == ReadinessState.READY.value


def test_state_vocabulary_exports_semantics() -> None:
    semantics = vocabulary()["semantics"]

    assert semantics["verdict"][Verdict.FAILED.value]["needs_attention"] is True
    assert semantics["readiness"][ReadinessState.READY.value]["can_update"] is True
    assert semantics["fleet_verdict"][FleetVerdict.READY.value]["successful"] is True
    update_capabilities = semantics["operation_action"]["update"]["capabilities"]
    assert {item["capability_id"] for item in update_capabilities} == {"update", "dependency-update", "python-update", "group-update"}
    assert all(item["requires_ready_init"] is True for item in update_capabilities)
    reason = semantics["reason_code"][ReasonCode.READINESS_STALE.value]
    assert reason["phase"] == OperationPhase.READY.value
    assert reason["auto_fix_action"] == AutoFixAction.INITIALIZE.value
    assert reason["can_auto_fix"] is True


def test_standalone_reporter_uses_canonical_vocabulary(tmp_path: Path) -> None:
    report_dir = tmp_path / "reports" / "latest" / "init"
    report_dir.mkdir(parents=True)
    (report_dir / "repo.json").write_text(
        json.dumps(
            {
                "repository": {"name": "repo", "path": str(tmp_path / "repo")},
                "repository_verdict": Verdict.READY.value,
                "reason_code": "READY",
                "scope": "INCLUDED",
                "readiness": {
                    "working_tree": "CLEAN",
                    "branch": "main",
                    "default_branch": "main",
                    "remote_state": "UP_TO_DATE",
                    "uv_lock": "PRESENT",
                    "safe_git_preparation": "NONE",
                },
            }
        ),
        encoding="utf-8",
    )

    completed = subprocess.run(
        ["python3", str(REPORTER_PATH), str(tmp_path / "reports"), "--action", "init"],
        check=True,
        capture_output=True,
        text=True,
    )

    assert f"Fleet Update Readiness: {FleetVerdict.READY.value}" in completed.stdout
    assert Verdict.READY.value in completed.stdout
