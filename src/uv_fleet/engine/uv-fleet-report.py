#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

VOCABULARY_PATH = Path(__file__).with_name("generated") / "state-vocabulary.json"


def load_vocabulary() -> dict[str, object]:
    try:
        return json.loads(VOCABULARY_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Canonical state vocabulary is unavailable: {exc}") from exc


VOCABULARY = load_vocabulary()
ENUMS = VOCABULARY["enums"]
VERDICT_SEMANTICS = VOCABULARY["semantics"]["verdict"]
KNOWN_VERDICTS = set(ENUMS["Verdict"].values())
FLEET_VERDICTS = set(ENUMS["FleetVerdict"].values())


def state(enum_name: str, member_name: str) -> str:
    try:
        return ENUMS[enum_name][member_name]
    except (KeyError, TypeError) as exc:
        raise RuntimeError(f"Canonical state {enum_name}.{member_name} is unavailable") from exc


VERDICT_UNKNOWN = state("Verdict", "UNKNOWN")
VERDICT_EXCLUDED = state("Verdict", "EXCLUDED")
VERDICT_UPDATED = state("Verdict", "UPDATED")
VERDICT_UNCHANGED = state("Verdict", "UNCHANGED")
VERDICT_READY = state("Verdict", "READY")
VERDICT_FAILED = state("Verdict", "FAILED")
VERDICT_MANUAL = state("Verdict", "MANUAL_ACTION_REQUIRED")
FLEET_UNKNOWN = state("FleetVerdict", "UNKNOWN")
FLEET_READY = state("FleetVerdict", "READY")
FLEET_READY_WITH_EXCLUSIONS = state("FleetVerdict", "READY_WITH_EXCLUSIONS")
FLEET_ATTENTION = state("FleetVerdict", "ATTENTION_REQUIRED")
SCOPE_INCLUDED = state("FleetScope", "INCLUDED")
READINESS_NOT_CHECKED = state("ReadinessState", "NOT_CHECKED")
CHECK_NOT_RUN = state("CheckState", "NOT_RUN")
SAFE_FIX_NONE = state("SafeGitPreparationState", "NONE")
ATTENTION = {
    verdict for verdict, semantics in VERDICT_SEMANTICS.items()
    if semantics["needs_attention"]
}
SUCCESS = {
    verdict for verdict, semantics in VERDICT_SEMANTICS.items()
    if semantics["successful"]
}




def provenance(report):
    value = report.get("provenance", {})
    return value if isinstance(value, dict) else {}


def fleet_run_id(report):
    return provenance(report).get("fleet_run_id")


def operation_id(report):
    return provenance(report).get("operation_id")


def finished_at(report):
    return provenance(report).get("finished_at") or ""

def load_reports(root: Path, action: str):
    directory = root / "latest" / action
    reports = []
    if directory.is_dir():
        for path in sorted(directory.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                data["_file"] = str(path)
                try:
                    data["_mtime_ns"] = path.stat().st_mtime_ns
                except OSError:
                    data["_mtime_ns"] = 0
                reports.append(data)
            except (OSError, json.JSONDecodeError):
                continue
    return reports


def select_run(
    reports,
    requested_fleet_run_id: str | None = None,
    requested_operation_id: str | None = None,
    all_runs: bool = False,
):
    if all_runs or not reports:
        return reports
    if requested_fleet_run_id:
        return [r for r in reports if fleet_run_id(r) == requested_fleet_run_id]
    if requested_operation_id:
        return [r for r in reports if operation_id(r) == requested_operation_id]
    with_identity = [r for r in reports if fleet_run_id(r) or operation_id(r)]
    if not with_identity:
        return reports
    latest = max(
        with_identity,
        key=lambda r: (str(finished_at(r)), int(r.get("_mtime_ns", 0))),
    )
    latest_fleet_run_id = fleet_run_id(latest)
    if latest_fleet_run_id:
        return [r for r in reports if fleet_run_id(r) == latest_fleet_run_id]
    latest_operation_id = operation_id(latest)
    return [r for r in reports if operation_id(r) == latest_operation_id]


def fleet_verdict(reports) -> str:
    if not reports:
        return FLEET_UNKNOWN
    verdicts = {r.get("repository_verdict", VERDICT_UNKNOWN) for r in reports}
    unknown = verdicts - KNOWN_VERDICTS
    if unknown:
        raise ValueError(f"Unknown repository verdicts: {', '.join(sorted(unknown))}")
    if verdicts & ATTENTION:
        result = FLEET_ATTENTION
    elif verdicts <= SUCCESS:
        result = FLEET_READY_WITH_EXCLUSIONS if VERDICT_EXCLUDED in verdicts else FLEET_READY
    else:
        result = FLEET_UNKNOWN
    if result not in FLEET_VERDICTS:
        raise ValueError(f"Fleet verdict is not in canonical vocabulary: {result}")
    return result


def row(report, action: str):
    repo = report.get("repository", {})
    reason_code = report.get("reason_code", READINESS_NOT_CHECKED)
    if report.get("repository_verdict") == VERDICT_EXCLUDED:
        if action == "init":
            return [
                repo.get("name", "?"), VERDICT_EXCLUDED, READINESS_NOT_CHECKED, READINESS_NOT_CHECKED,
                READINESS_NOT_CHECKED, READINESS_NOT_CHECKED, READINESS_NOT_CHECKED, READINESS_NOT_CHECKED, SAFE_FIX_NONE,
                reason_code,
            ]
        return [
            repo.get("name", "?"), VERDICT_EXCLUDED, READINESS_NOT_CHECKED, READINESS_NOT_CHECKED,
            READINESS_NOT_CHECKED, READINESS_NOT_CHECKED, CHECK_NOT_RUN, CHECK_NOT_RUN, reason_code,
        ]
    if action == "init":
        readiness = report.get("readiness", {})
        return [
            repo.get("name", "?"),
            report.get("scope", SCOPE_INCLUDED),
            report.get("repository_verdict", "?"),
            readiness.get("working_tree", "?"),
            readiness.get("branch", "?"),
            readiness.get("default_branch", "?"),
            readiness.get("remote_state", "?"),
            readiness.get("uv_lock", "?"),
            readiness.get("safe_git_preparation", "?"),
            reason_code,
        ]

    git = report.get("git", {})
    deps = report.get("dependencies", {})
    validation = report.get("validation", {})
    return [
        repo.get("name", "?"),
        report.get("repository_verdict", "?"),
        git.get("remote_state", "?"),
        deps.get("uv_lock", "?"),
        git.get("worktree_invariant", "?"),
        deps.get("lock_drift", "?"),
        validation.get("security_audit", "?"),
        validation.get("tests", "?"),
        reason_code,
    ]


def summary_lines(reports, action: str):
    counts = Counter(r.get("repository_verdict", VERDICT_UNKNOWN) for r in reports)
    fleet_ids = sorted({value for r in reports if (value := fleet_run_id(r))})
    operation_ids = sorted({value for r in reports if (value := operation_id(r))})
    label = "Fleet Update Readiness" if action == "init" else "Fleet Verdict"
    yield f"{label}: {fleet_verdict(reports)}"
    excluded = counts[VERDICT_EXCLUDED]
    yield f"Repositories: {len(reports)}"
    yield f"Included: {len(reports) - excluded}"
    yield f"Excluded: {excluded}"
    yield f"Checked: {len(reports) - excluded}"
    if fleet_ids:
        yield f"Fleet Run ID: {fleet_ids[0] if len(fleet_ids) == 1 else 'MIXED (' + ', '.join(fleet_ids) + ')'}"
    elif len(operation_ids) == 1:
        yield f"Operation ID: {operation_ids[0]}"
    for key in (VERDICT_UPDATED, VERDICT_UNCHANGED, VERDICT_READY, VERDICT_EXCLUDED, VERDICT_FAILED, VERDICT_MANUAL):
        if counts[key]:
            yield f"{key}: {counts[key]}"


def table(reports, action: str):
    for line in summary_lines(reports, action):
        print(line)
    print()
    if action == "init":
        headers = ["Repository", "Scope", "Readiness", "Worktree", "Branch", "Default", "Remote", "uv.lock", "Safe Fixes", "Reason Code"]
    else:
        headers = ["Repository", "Verdict", "Remote", "uv.lock", "Worktree", "Lock Drift", "Audit", "Tests", "Reason Code"]
    rows = [row(r, action) for r in reports]
    widths = [len(x) for x in headers]
    for values in rows:
        for i, value in enumerate(values):
            widths[i] = max(widths[i], len(str(value)))
    print("  ".join(h.ljust(widths[i]) for i, h in enumerate(headers)))
    print("  ".join("-" * widths[i] for i in range(len(headers))))
    for values in rows:
        print("  ".join(str(v).ljust(widths[i]) for i, v in enumerate(values)))


def markdown(reports, action: str):
    label = "Fleet Update Readiness" if action == "init" else "Fleet Verdict"
    print(f"**{label}:** {fleet_verdict(reports)}  ")
    print(f"**Repositories:** {len(reports)}")
    print()
    if action == "init":
        headers = ["Repository", "Scope", "Readiness", "Worktree", "Branch", "Default", "Remote", "uv.lock", "Safe Fixes", "Reason Code"]
    else:
        headers = ["Repository", "Verdict", "Remote", "uv.lock", "Worktree", "Lock Drift", "Audit", "Tests", "Reason Code"]
    print("| " + " | ".join(headers) + " |")
    print("| " + " | ".join(["---"] * len(headers)) + " |")
    for report in reports:
        values = [str(v).replace("|", "\\|") for v in row(report, action)]
        print("| " + " | ".join(values) + " |")

def write_retry_file(reports, path: Path):
    names = [r.get("repository", {}).get("name", "") for r in reports if r.get("repository_verdict") in ATTENTION]
    names = [n for n in names if n]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(names) + ("\n" if names else ""), encoding="utf-8")
    return names


def main():
    parser = argparse.ArgumentParser(description="Aggregate uv-fleet-updater JSON reports")
    parser.add_argument("report_dir", type=Path)
    parser.add_argument("--action", default="update")
    parser.add_argument("--format", choices=["table", "markdown", "json"], default="table")
    parser.add_argument("--retry-file", type=Path, help="write repository names that still need attention")
    identity = parser.add_mutually_exclusive_group()
    identity.add_argument("--fleet-run-id", help="show one explicit fleet orchestration run")
    identity.add_argument("--operation-id", help="show one explicit repository operation")
    parser.add_argument("--all-runs", action="store_true", help="do not filter mixed latest files to the newest run")
    args = parser.parse_args()
    reports = select_run(
        load_reports(args.report_dir, args.action),
        requested_fleet_run_id=args.fleet_run_id,
        requested_operation_id=args.operation_id,
        all_runs=args.all_runs,
    )
    if args.retry_file is not None:
        write_retry_file(reports, args.retry_file)
    if args.format == "json":
        payload = {
            "fleet_verdict": fleet_verdict(reports),
            "action": args.action,
            "fleet_run_id": fleet_run_id(reports[0]) if reports and len({fleet_run_id(r) for r in reports}) == 1 else None,
            "repositories": [{k: v for k, v in report.items() if not k.startswith("_")} for report in reports],
        }
        print(json.dumps(payload, indent=2, sort_keys=True))
    elif args.format == "markdown":
        markdown(reports, args.action)
    else:
        table(reports, args.action)
    return 0 if reports else 1


if __name__ == "__main__":
    raise SystemExit(main())
