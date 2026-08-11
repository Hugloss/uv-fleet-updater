from __future__ import annotations

from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.operation import OperationReport
from uv_fleet.core.time import utc_now
from uv_fleet.core.vocabulary import AuditState, CheckState, ExecutionStatus, FleetScope, ValidationState, Verdict
from uv_fleet.engine.context import OperationContext
from uv_fleet.engine.git import fingerprint
from uv_fleet.engine.operations.validation import validate_repository
from uv_fleet.engine.project import policy_snapshot
from uv_fleet.engine.reporting import execution, provenance


def run(context: OperationContext):
    started = utc_now()
    before = fingerprint(context.repository, context.cancel_requested)
    policy = policy_snapshot(context.repository)
    validation, stdout, stderr = validate_repository(context.repository, policy, context.cancel_requested)
    if validation.tests is CheckState.FAILED:
        reason, verdict = ReasonCode.TESTS_FAILED, Verdict.FAILED
    elif validation.security_audit is AuditState.VULNERABILITIES_FOUND and policy.values.fail_on_audit:
        reason, verdict = ReasonCode.VULNERABILITIES_FOUND, Verdict.FAILED
    elif validation.environment_sync is CheckState.FAILED or validation.lockfile is ValidationState.INVALID or validation.environment is ValidationState.INVALID:
        reason, verdict = ReasonCode.VERIFICATION_FAILED, Verdict.FAILED
    elif validation.security_audit is AuditState.UNAVAILABLE and policy.values.require_audit:
        reason, verdict = ReasonCode.AUDIT_UNAVAILABLE, Verdict.FAILED
    else:
        reason, verdict = ReasonCode.READY, Verdict.READY
    report = OperationReport(
        action=context.action,
        target=context.target,
        provenance=provenance(
            context,
            started,
            before,
            fingerprint(context.repository, context.cancel_requested),
            policy,
        ),
        repository=context.identity,
        execution_status=ExecutionStatus.COMPLETED if verdict.successful else ExecutionStatus.FAILED,
        repository_verdict=verdict,
        reason_code=reason,
        scope=FleetScope.INCLUDED,
        policy=policy,
        validation=validation,
    )
    return execution(0 if verdict.successful else 1, stdout, stderr, report)
