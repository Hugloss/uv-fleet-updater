from enum import StrEnum


class ExecutionStatus(StrEnum):
    NOT_RUN = "NOT_RUN"
    COMPLETED = "COMPLETED"
    BLOCKED = "BLOCKED"
    SKIPPED = "SKIPPED"
    FAILED = "FAILED"


class Verdict(StrEnum):
    UNKNOWN = "UNKNOWN"
    NOT_CHECKED = "NOT_CHECKED"
    READY = "READY"
    UPDATED = "UPDATED"
    UNCHANGED = "UNCHANGED"
    FAILED = "FAILED"
    MANUAL_ACTION_REQUIRED = "MANUAL_ACTION_REQUIRED"
    EXCLUDED = "EXCLUDED"

    @property
    def needs_attention(self) -> bool:
        return self in {Verdict.FAILED, Verdict.MANUAL_ACTION_REQUIRED}

    @property
    def successful(self) -> bool:
        return self in {Verdict.READY, Verdict.UPDATED, Verdict.UNCHANGED, Verdict.EXCLUDED}

    @property
    def dependency_update_successful(self) -> bool:
        return self in {Verdict.UPDATED, Verdict.UNCHANGED}


class OperationAction(StrEnum):
    STATUS = "status"
    INIT = "init"
    PLAN = "plan"
    UPDATE = "update"
    VERIFY = "verify"
    GIT_READY = "git-ready"
    GIT_PREPARE = "git-prepare"
    PREPARE_REVIEW = "prepare-review"
    RECIPE = "recipe"
    ADOPT_UV = "adopt-uv"


class DirectAttemptStatus(StrEnum):
    CLAIMED = "CLAIMED"
    EFFECT_STARTED = "EFFECT_STARTED"
    COMPLETED = "COMPLETED"
    OUTCOME_UNKNOWN = "OUTCOME_UNKNOWN"
    RECONCILING = "RECONCILING"
    CONFIRMED_NOT_APPLIED = "CONFIRMED_NOT_APPLIED"
    PARTIALLY_APPLIED = "PARTIALLY_APPLIED"
    INDETERMINATE = "INDETERMINATE"
    ACKNOWLEDGED = "ACKNOWLEDGED"


class ReconciliationOutcome(StrEnum):
    CONFIRMED_APPLIED = "CONFIRMED_APPLIED"
    CONFIRMED_NOT_APPLIED = "CONFIRMED_NOT_APPLIED"
    PARTIALLY_APPLIED = "PARTIALLY_APPLIED"
    INDETERMINATE = "INDETERMINATE"


class OperationDiagnosticCode(StrEnum):
    ENGINE_CONTRACT_INVALID = "ENGINE_CONTRACT_INVALID"
    ENGINE_REPORT_MISSING = "ENGINE_REPORT_MISSING"


class SummaryKind(StrEnum):
    OPERATION = "operation"
    UPDATE_READINESS = "update_readiness"


class ResolutionState(StrEnum):
    NOT_RUN = "NOT_RUN"
    UPDATED = "UPDATED"
    NO_UPDATES = "NO_UPDATES"
    FAILED = "FAILED"
    PLAN_COMPLETED = "PLAN_COMPLETED"
    PLAN_FAILED = "PLAN_FAILED"
    LOWEST_DIRECT = "LOWEST_DIRECT"


class FileState(StrEnum):
    MISSING = "MISSING"
    UNCHANGED = "UNCHANGED"
    CHANGED = "CHANGED"


class LockDriftState(StrEnum):
    NOT_RUN = "NOT_RUN"
    NONE = "NONE"
    DETECTED = "DETECTED"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class SnapshotState(StrEnum):
    NOT_RUN = "NOT_RUN"
    UNCHANGED = "UNCHANGED"
    CHANGED = "CHANGED"
    FAILED = "FAILED"


class CheckState(StrEnum):
    NOT_RUN = "NOT_RUN"
    PASSED = "PASSED"
    FAILED = "FAILED"


class ValidationState(StrEnum):
    NOT_RUN = "NOT_RUN"
    VALID = "VALID"
    INVALID = "INVALID"
    MISSING = "MISSING"


class AuditState(StrEnum):
    NOT_RUN = "NOT_RUN"
    PASSED = "PASSED"
    VULNERABILITIES_FOUND = "VULNERABILITIES_FOUND"
    UNAVAILABLE = "UNAVAILABLE"
    NOT_SUPPORTED = "NOT_SUPPORTED"
    SKIPPED = "SKIPPED"


class DeferredCheck(StrEnum):
    LOCK_VALIDATION = "lock_validation"
    ENVIRONMENT_SYNC = "environment_sync"
    SECURITY_AUDIT = "security_audit"
    PYTEST = "pytest"
    DEPENDENCY_RESOLUTION = "dependency_resolution"
    DEPENDENCY_DIFF = "dependency_diff"
