from __future__ import annotations

import argparse

from uv_fleet.application import ApplicationRuntime
from uv_fleet.core.errors import FleetDomainError


def run_recovery_command(runtime: ApplicationRuntime, args: argparse.Namespace) -> int | None:
    if args.command != "dev":
        return None
    if args.dev_command == "direct-attempts":
        attempts = runtime.direct_attempts.unresolved()
        if not attempts:
            print("No unresolved direct-operation attempts.")
            return 0
        print("Direct-operation attempts requiring inspection")
        for attempt in attempts:
            print(
                f"- {attempt.operation_id} repository={attempt.repository_path} "
                f"action={attempt.action.value} safety={attempt.safety.value}"
            )
            if attempt.reconciliation is not None:
                print(
                    f"  reconciliation={attempt.reconciliation.outcome.value} "
                    f"retry_safe={str(attempt.reconciliation.retry_safe).lower()}"
                )
                print(f"  {attempt.reconciliation.reason}")
            elif attempt.note:
                print(f"  {attempt.note}")
        return 2
    if args.dev_command == "acknowledge-attempt":
        try:
            attempt = runtime.direct_attempts.acknowledge(args.operation_id, note=args.note)
        except FleetDomainError as exc:
            print(str(exc))
            return 2
        print(f"Acknowledged {attempt.operation_id}")
        print(f"Repository: {attempt.repository_path}")
        return 0
    if args.dev_command == "reconcile-attempt":
        try:
            attempt = runtime.recovery.reconcile(args.operation_id)
        except FleetDomainError as exc:
            print(str(exc))
            return 2
        print(f"Reconciled {attempt.operation_id}: {attempt.status.value}")
        if attempt.reconciliation is not None:
            print(f"Outcome: {attempt.reconciliation.outcome.value}")
            print(f"Retry safe: {str(attempt.reconciliation.retry_safe).lower()}")
            print(f"Reason: {attempt.reconciliation.reason}")
        return 0 if not attempt.quarantines_repository else 2
    if args.dev_command != "invariants":
        return None
    status = runtime.recovery.status()
    if args.invariant_action == "repair-plan":
        plan = status.repair_plan
        if not plan.findings:
            print("No invariant findings; no repair plan required.")
            return 0
        print("Invariant repair plan")
        for action in plan.actions:
            print(
                f"- {action.action} target={action.target} "
                f"confirmation={str(action.requires_confirmation).lower()}"
            )
            print(f"  {action.explanation}")
        if not plan.actions:
            print("No automatic/mechanical repair action is safe for the current findings.")
        return 2
    audit = status.invariants
    if not audit.findings:
        print("All checked UV Fleet invariants hold.")
        return 0
    print("UV Fleet invariant findings")
    for finding in audit.findings:
        print(f"- {finding.severity.value} {finding.code}: {finding.message}")
    return 0 if audit.healthy else 2
