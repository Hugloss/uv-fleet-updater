from enum import StrEnum


class ToolStatus(StrEnum):
    READY = "READY"
    MISSING = "MISSING"
    VERSION_UNSUPPORTED = "VERSION_UNSUPPORTED"
    BROKEN = "BROKEN"
    OPTIONAL_MISSING = "OPTIONAL_MISSING"


class ToolHealthReason(StrEnum):
    NONE = "NONE"
    TOOL_BROKEN = "TOOL_BROKEN"
    UV_VERSION_UNSUPPORTED = "UV_VERSION_UNSUPPORTED"
    TOOL_MISSING = "TOOL_MISSING"
    OPTIONAL_TOOL_MISSING = "OPTIONAL_TOOL_MISSING"


class SystemHealthStatus(StrEnum):
    READY = "READY"
    SETUP_REQUIRED = "SETUP_REQUIRED"




class UvRecipeId(StrEnum):
    LOCK_CHECK = "LOCK_CHECK"
    OUTDATED = "OUTDATED"
    FORMAT_CHECK = "FORMAT_CHECK"
    TYPE_CHECK = "TYPE_CHECK"
    AUDIT = "AUDIT"
    SYNC_LOCKED = "SYNC_LOCKED"
    BUILD = "BUILD"
    SBOM = "SBOM"
    RUN_TASK = "RUN_TASK"


class CommandSafety(StrEnum):
    READ_ONLY = "READ_ONLY"
    ENVIRONMENT_MUTATION = "ENVIRONMENT_MUTATION"
    WORKTREE_MUTATION = "WORKTREE_MUTATION"


class MigrationMode(StrEnum):
    ADOPT = "ADOPT"


class PythonCampaignMode(StrEnum):
    DEVELOPMENT = "DEVELOPMENT"
    MINIMUM_SUPPORTED = "MINIMUM_SUPPORTED"


class WorkflowExecutionStatus(StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    ATTENTION_REQUIRED = "ATTENTION_REQUIRED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class WorkflowHealthChange(StrEnum):
    FIRST_RUN = "FIRST_RUN"
    UNCHANGED = "UNCHANGED"
    NEW_ISSUES = "NEW_ISSUES"
    RESOLVED = "RESOLVED"
    IMPROVED = "IMPROVED"
    REGRESSED = "REGRESSED"


class MigrationSource(StrEnum):
    UV = "UV"
    PYPROJECT = "PYPROJECT"
    PIP_REQUIREMENTS = "PIP_REQUIREMENTS"
    PIP_TOOLS = "PIP_TOOLS"
    POETRY = "POETRY"
    PDM = "PDM"
    RYE = "RYE"
    UNKNOWN = "UNKNOWN"


class MigrationReadiness(StrEnum):
    ALREADY_UV = "ALREADY_UV"
    SAFE_AUTOMATIC = "SAFE_AUTOMATIC"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    UNSUPPORTED = "UNSUPPORTED"


class FleetScope(StrEnum):
    INCLUDED = "INCLUDED"
    EXCLUDED = "EXCLUDED"


class FleetVerdict(StrEnum):
    UNKNOWN = "UNKNOWN"
    READY = "READY"
    READY_WITH_EXCLUSIONS = "READY_WITH_EXCLUSIONS"
    ATTENTION_REQUIRED = "ATTENTION_REQUIRED"

    @property
    def needs_attention(self) -> bool:
        return self is FleetVerdict.ATTENTION_REQUIRED

    @property
    def successful(self) -> bool:
        return self in {FleetVerdict.READY, FleetVerdict.READY_WITH_EXCLUSIONS}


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


class ResultFreshness(StrEnum):
    CURRENT = "CURRENT"
    STALE = "STALE"


class ReadinessState(StrEnum):
    NOT_CHECKED = "NOT_CHECKED"
    READY = "READY"
    STALE = "STALE"
    MANUAL_ACTION_REQUIRED = "MANUAL_ACTION_REQUIRED"
    FAILED = "FAILED"

    @property
    def can_update(self) -> bool:
        return self is ReadinessState.READY

    @property
    def needs_attention(self) -> bool:
        return self in {ReadinessState.MANUAL_ACTION_REQUIRED, ReadinessState.FAILED}


class RiskLevel(StrEnum):
    NONE = "NONE"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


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


class FleetRunStatus(StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    CANCELLING = "CANCELLING"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"

    @property
    def terminal(self) -> bool:
        return self in {FleetRunStatus.COMPLETED, FleetRunStatus.CANCELLED, FleetRunStatus.FAILED}

    @property
    def can_request_cancel(self) -> bool:
        return self in {FleetRunStatus.QUEUED, FleetRunStatus.RUNNING}

    @property
    def cancel_request_satisfied(self) -> bool:
        return self in {FleetRunStatus.CANCELLING, FleetRunStatus.CANCELLED}

    @property
    def accepts_repository_completion(self) -> bool:
        return self in {FleetRunStatus.RUNNING, FleetRunStatus.CANCELLING}


class FleetRunOutcome(StrEnum):
    IN_PROGRESS = "IN_PROGRESS"
    SUCCESS = "SUCCESS"
    ATTENTION_REQUIRED = "ATTENTION_REQUIRED"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"

    @property
    def needs_attention(self) -> bool:
        return self in {FleetRunOutcome.ATTENTION_REQUIRED, FleetRunOutcome.FAILED}


class FleetRunEventType(StrEnum):
    RUN_QUEUED = "RUN_QUEUED"
    TARGETS_CAPTURED = "TARGETS_CAPTURED"
    RUN_STARTED = "RUN_STARTED"
    REPOSITORY_STARTED = "REPOSITORY_STARTED"
    REPOSITORY_COMPLETED = "REPOSITORY_COMPLETED"
    RUN_CANCEL_REQUESTED = "RUN_CANCEL_REQUESTED"
    RUN_COMPLETED = "RUN_COMPLETED"
    RUN_CANCELLED = "RUN_CANCELLED"
    RUN_FAILED = "RUN_FAILED"


class OperationDiagnosticCode(StrEnum):
    ENGINE_CONTRACT_INVALID = "ENGINE_CONTRACT_INVALID"
    ENGINE_REPORT_MISSING = "ENGINE_REPORT_MISSING"


class SummaryKind(StrEnum):
    OPERATION = "operation"
    UPDATE_READINESS = "update_readiness"


class ReadinessCheckState(StrEnum):
    NOT_CHECKED = "NOT_CHECKED"
    READY = "READY"
    NOT_READY = "NOT_READY"


class GitBranchState(StrEnum):
    NOT_CHECKED = "NOT_CHECKED"
    NAMED = "NAMED"
    DETACHED = "DETACHED"
    UNAVAILABLE = "UNAVAILABLE"


class WorktreeState(StrEnum):
    NOT_CHECKED = "NOT_CHECKED"
    UNKNOWN = "UNKNOWN"
    CLEAN = "CLEAN"
    DIRTY = "DIRTY"
    NOT_GIT = "NOT_GIT"


class LockPresenceState(StrEnum):
    NOT_CHECKED = "NOT_CHECKED"
    UNKNOWN = "UNKNOWN"
    PRESENT = "PRESENT"
    MISSING = "MISSING"


class PythonPinReadiness(StrEnum):
    NOT_CHECKED = "NOT_CHECKED"
    OPTIONAL = "OPTIONAL"
    PRESENT = "PRESENT"
    REQUIRED_MISSING = "REQUIRED_MISSING"


class SafeGitPreparationState(StrEnum):
    NONE = "NONE"
    APPLIED = "APPLIED"


class UvCompatibilityState(StrEnum):
    NOT_CHECKED = "NOT_CHECKED"
    UNKNOWN = "UNKNOWN"
    MISSING = "MISSING"
    COMPATIBLE = "COMPATIBLE"
    TOO_OLD = "TOO_OLD"


class RemoteState(StrEnum):
    NOT_CHECKED = "NOT_CHECKED"
    UP_TO_DATE = "UP_TO_DATE"
    BEHIND = "BEHIND"
    AHEAD = "AHEAD"
    DIVERGED = "DIVERGED"
    UNAVAILABLE = "UNAVAILABLE"
    NO_REMOTE = "NO_REMOTE"
    LOCAL_ONLY = "LOCAL_ONLY"
    NO_DEFAULT_BRANCH = "NO_DEFAULT_BRANCH"
    NO_UPSTREAM = "NO_UPSTREAM"
    WRONG_UPSTREAM = "WRONG_UPSTREAM"


class GitFinalState(StrEnum):
    UNKNOWN = "UNKNOWN"
    NOT_GIT = "NOT_GIT"
    WRONG_PROJECT_ROOT = "WRONG_PROJECT_ROOT"
    CLEAN = "CLEAN"
    DIRTY = "DIRTY"
    UNEXPECTED_BASELINE_CHANGES = "UNEXPECTED_BASELINE_CHANGES"
    UNEXPECTED_CHANGES = "UNEXPECTED_CHANGES"
    CHANGED_BY_UPDATE = "CHANGED_BY_UPDATE"
    CHANGED_BY_FAILED_UPDATE = "CHANGED_BY_FAILED_UPDATE"
    GIT_POSITION_CHANGED = "GIT_POSITION_CHANGED"


class InvariantState(StrEnum):
    NOT_RUN = "NOT_RUN"
    PASSED = "PASSED"
    FAILED = "FAILED"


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


class DependencyKind(StrEnum):
    DIRECT = "direct"
    TRANSITIVE = "transitive"


class DependencyChangeKind(StrEnum):
    ADDED = "ADDED"
    REMOVED = "REMOVED"
    VERSION = "VERSION"
    SOURCE = "SOURCE"
    ARTIFACT = "ARTIFACT"
    METADATA = "METADATA"


class PolicySource(StrEnum):
    FLEET_POLICY = "FLEET_POLICY"
    UV_ENVIRONMENT = "UV_ENVIRONMENT"
    PROJECT = "PROJECT"
    BUILTIN_DEFAULT = "BUILTIN_DEFAULT"
    DERIVED = "DERIVED"
    AMBIENT_OR_DEFAULT = "AMBIENT_OR_DEFAULT"
    ABSENT = "ABSENT"


class WorkspaceMode(StrEnum):
    AUTO = "auto"
    ROOT = "root"
    ALL = "all"


class WorkspaceScope(StrEnum):
    ROOT_ONLY = "ROOT_ONLY"
    ALL_PACKAGES = "ALL_PACKAGES"


class ResolutionStrategy(StrEnum):
    HIGHEST = "highest"
    LOWEST = "lowest"
    LOWEST_DIRECT = "lowest-direct"


class PrereleaseStrategy(StrEnum):
    DISALLOW = "disallow"
    ALLOW = "allow"
    IF_NECESSARY = "if-necessary"
    EXPLICIT = "explicit"
    IF_NECESSARY_OR_EXPLICIT = "if-necessary-or-explicit"


class IndexPolicy(StrEnum):
    PROJECT_CONFIGURED = "PROJECT_CONFIGURED"
    DEFAULT_OR_USER_CONFIG = "DEFAULT_OR_USER_CONFIG"


class DeferredCheck(StrEnum):
    LOCK_VALIDATION = "lock_validation"
    ENVIRONMENT_SYNC = "environment_sync"
    SECURITY_AUDIT = "security_audit"
    PYTEST = "pytest"
    DEPENDENCY_RESOLUTION = "dependency_resolution"
    DEPENDENCY_DIFF = "dependency_diff"
