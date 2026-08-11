from __future__ import annotations

import argparse

from uv_fleet.application import ApplicationRuntime
from uv_fleet.core.capability_registry import capability_for
from uv_fleet.core.errors import FleetDomainError
from uv_fleet.services.journal_diagnostics import profile_journal_reads


def run_observability_command(runtime: ApplicationRuntime, args: argparse.Namespace) -> int | None:
    if args.command != "dev":
        return None
    if args.dev_command == "projection-profile":
        try:
            print(profile_journal_reads(runtime.database, samples=args.samples).render())
        except FleetDomainError as exc:
            print(str(exc))
            return 2
        return 0
    if args.dev_command != "explain-run":
        return None
    journal = runtime.state.journal
    detail = journal.read_view().run_detail(args.fleet_run_id)
    if detail is None:
        print(f"Unknown fleet run: {args.fleet_run_id}")
        return 2
    capability = capability_for(detail.run.action, detail.run.target)
    print(f"Run: {detail.run.fleet_run_id}")
    print(f"Capability: {capability.capability_id}")
    print(f"Action: {detail.run.action.value}")
    print(f"Target: {detail.run.target.model_dump_json() if detail.run.target is not None else 'None'}")
    print(f"Status: {detail.run.status.value}")
    print(f"Progress: {detail.run.progress.completed}/{detail.run.progress.total}")
    if detail.run.failure is not None:
        print(
            f"Failure: {detail.run.failure.code} "
            f"stage={detail.run.failure.stage.value} retryable={str(detail.run.failure.retryable).lower()}"
        )
        print(f"Failure message: {detail.run.failure.message}")
        for attempt in detail.run.failure.attempts:
            print(f"  repository={attempt.repository_id} operation={attempt.operation_id}")
            if attempt.reconciliation is None:
                continue
            reconciliation = attempt.reconciliation
            print(
                f"    reconciliation={reconciliation.outcome.value} "
                f"retry_safe={str(reconciliation.retry_safe).lower()}"
            )
            print(f"    {reconciliation.reason}")
            if reconciliation.baseline is not None:
                print(f"    baseline_state={reconciliation.baseline.state_id}")
            if reconciliation.current is not None:
                print(f"    current_state={reconciliation.current.state_id}")
    print("Lifecycle:")
    batch = journal.run_events(detail.run.fleet_run_id, 0)
    for event in batch.events:
        suffix = f" repository={event.repository_id}" if event.repository_id else ""
        if event.operation_id:
            suffix += f" operation={event.operation_id}"
        print(f"  {event.sequence:>3}  {event.event_type.value}{suffix}")
    print("Operations:")
    if not detail.operations:
        print("  none committed")
    for report in detail.operations:
        print(
            f"  {report.repository.name}: {report.repository_verdict.value} "
            f"({report.reason_code.value}) operation={report.provenance.operation_id}"
        )
    return 0
