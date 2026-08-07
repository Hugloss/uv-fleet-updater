#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

ATTENTION = {"FAILED", "MANUAL_ACTION_REQUIRED"}
SUCCESS = {"READY", "UPDATED", "UNCHANGED"}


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


def select_run(reports, requested_run_id: str | None = None, all_runs: bool = False):
    if all_runs or not reports:
        return reports
    if requested_run_id:
        return [r for r in reports if r.get("run_id") == requested_run_id]
    with_run = [r for r in reports if r.get("run_id")]
    if not with_run:
        return reports
    latest = max(
        with_run,
        key=lambda r: (str(r.get("generated_at", "")), int(r.get("_mtime_ns", 0))),
    )
    latest_run_id = latest.get("run_id")
    return [r for r in reports if r.get("run_id") == latest_run_id]


def fleet_verdict(reports) -> str:
    if not reports:
        return "UNKNOWN"
    verdicts = {r.get("repository_verdict", "UNKNOWN") for r in reports}
    if verdicts & ATTENTION:
        return "ATTENTION_REQUIRED"
    if verdicts <= SUCCESS:
        return "READY"
    return "UNKNOWN"


def row(report):
    git = report.get("git", {})
    deps = report.get("dependencies", {})
    validation = report.get("validation", {})
    repo = report.get("repository", {})
    return [
        repo.get("name", "?"),
        report.get("repository_verdict", "?"),
        git.get("remote_state", "?"),
        deps.get("uv_lock", "?"),
        git.get("worktree_invariant", "?"),
        deps.get("lock_drift", "?"),
        validation.get("security_audit", "?"),
        validation.get("tests", "?"),
        report.get("next_action", ""),
    ]


def summary_lines(reports):
    counts = Counter(r.get("repository_verdict", "UNKNOWN") for r in reports)
    run_ids = sorted({r.get("run_id", "") for r in reports if r.get("run_id")})
    yield f"Fleet Verdict: {fleet_verdict(reports)}"
    yield f"Repositories: {len(reports)}"
    if run_ids:
        yield f"Run ID: {run_ids[0] if len(run_ids) == 1 else 'MIXED (' + ', '.join(run_ids) + ')'}"
    for key in ("UPDATED", "UNCHANGED", "READY", "FAILED", "MANUAL_ACTION_REQUIRED"):
        if counts[key]:
            yield f"{key}: {counts[key]}"


def table(reports):
    for line in summary_lines(reports):
        print(line)
    print()
    headers = ["Repository", "Verdict", "Remote", "uv.lock", "Worktree", "Lock Drift", "Audit", "Tests", "Next Action"]
    rows = [row(r) for r in reports]
    widths = [len(x) for x in headers]
    for values in rows:
        for i, value in enumerate(values):
            widths[i] = max(widths[i], len(str(value)))
    print("  ".join(h.ljust(widths[i]) for i, h in enumerate(headers)))
    print("  ".join("-" * widths[i] for i in range(len(headers))))
    for values in rows:
        print("  ".join(str(v).ljust(widths[i]) for i, v in enumerate(values)))


def markdown(reports):
    print(f"**Fleet Verdict:** {fleet_verdict(reports)}  ")
    print(f"**Repositories:** {len(reports)}")
    print()
    headers = ["Repository", "Verdict", "Remote", "uv.lock", "Worktree", "Lock Drift", "Audit", "Tests", "Next Action"]
    print("| " + " | ".join(headers) + " |")
    print("| " + " | ".join(["---"] * len(headers)) + " |")
    for report in reports:
        values = [str(v).replace("|", "\\|") for v in row(report)]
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
    parser.add_argument("--run-id", help="show one explicit fleet run id")
    parser.add_argument("--all-runs", action="store_true", help="do not filter mixed latest files to the newest run")
    args = parser.parse_args()
    reports = select_run(load_reports(args.report_dir, args.action), args.run_id, args.all_runs)
    if args.retry_file is not None:
        write_retry_file(reports, args.retry_file)
    if args.format == "json":
        payload = {
            "fleet_verdict": fleet_verdict(reports),
            "action": args.action,
            "run_id": reports[0].get("run_id") if reports and len({r.get("run_id") for r in reports}) == 1 else None,
            "repositories": [{k: v for k, v in report.items() if not k.startswith("_")} for report in reports],
        }
        print(json.dumps(payload, indent=2, sort_keys=True))
    elif args.format == "markdown":
        markdown(reports)
    else:
        table(reports)
    return 0 if reports else 1


if __name__ == "__main__":
    raise SystemExit(main())
