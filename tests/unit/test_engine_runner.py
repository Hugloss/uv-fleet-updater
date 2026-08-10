from pathlib import Path

import pytest

from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.operation import OperationAction, OperationDiagnosticCode
from uv_fleet.integrations.engine import EngineRunner


CANONICAL_SCRIPT = r'''#!/usr/bin/env bash
set -euo pipefail
mkdir -p "$UV_FLEET_REPORT_DIR/latest/$1"
repo_id="$(python3 -S - "$PWD" <<'PY_ID'
import hashlib,sys
print("repo-" + hashlib.sha256(sys.argv[1].encode()).hexdigest()[:20])
PY_ID
)"
cat > "$UV_FLEET_REPORT_DIR/latest/$1/repo.json" <<JSON
{
  "schema_version": 13,
  "summary_kind": "update_readiness",
  "provenance": {
    "operation_id": "$UV_FLEET_OPERATION_ID",
    "fleet_run_id": "$UV_FLEET_FLEET_RUN_ID",
    "started_at": "$UV_FLEET_OPERATION_STARTED_AT",
    "finished_at": "$(python3 -S -c 'from datetime import datetime,timezone; print(datetime.now(timezone.utc).isoformat().replace("+00:00","Z"))')",
    "repository_id": "$repo_id",
    "policy_id": null,
    "before": null,
    "after": null
  },
  "action": "$1",
  "repository": {"repository_id": "$repo_id", "name": "repo", "path": "$PWD"},
  "execution_status": "COMPLETED",
  "repository_verdict": "READY",
  "reason_code": "READY",
  "scope": "INCLUDED"
}
JSON
printf 'human output\n'
'''


def test_engine_runner_reads_canonical_report(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository = tmp_path / "repo"
    repository.mkdir()
    script = tmp_path / "engine.sh"
    script.write_text(CANONICAL_SCRIPT, encoding="utf-8")
    script.chmod(0o755)
    monkeypatch.setattr("uv_fleet.integrations.engine.ENGINE_SCRIPT", script)

    execution = EngineRunner(timeout_seconds=5).run(
        repository,
        OperationAction.INIT,
        fleet_run_id="fleet-test",
    )

    assert execution.returncode == 0
    assert execution.report.provenance.fleet_run_id == "fleet-test"
    assert execution.report.provenance.operation_id.startswith("op-")
    assert execution.report.repository.repository_id == execution.report.provenance.repository_id
    assert execution.report.reason_code is ReasonCode.READY


def test_engine_runner_rejects_report_contract_drift(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository = tmp_path / "repo"
    repository.mkdir()
    script = tmp_path / "engine.sh"
    script.write_text(CANONICAL_SCRIPT.replace('"scope": "INCLUDED"', '"scope": "INCLUDED",\n  "unexpected_contract_field": true'), encoding="utf-8")
    script.chmod(0o755)
    monkeypatch.setattr("uv_fleet.integrations.engine.ENGINE_SCRIPT", script)

    execution = EngineRunner(timeout_seconds=5).run(
        repository,
        OperationAction.INIT,
        fleet_run_id="fleet-test",
    )

    assert execution.report.reason_code is ReasonCode.ENGINE_CONTRACT_INVALID
    assert execution.report.diagnostic is not None
    assert execution.report.diagnostic.code is OperationDiagnosticCode.ENGINE_CONTRACT_INVALID
    assert "unexpected_contract_field" in execution.report.diagnostic.detail
