from __future__ import annotations

from enum import StrEnum


class ErrorKind(StrEnum):
    """Transport-independent semantic category for expected domain failures."""

    INVALID_REQUEST = "INVALID_REQUEST"
    NOT_FOUND = "NOT_FOUND"
    CONFLICT = "CONFLICT"
    INTERNAL = "INTERNAL"


class FleetDomainError(Exception):
    """Base class for expected domain failures that cross service/API boundaries."""

    code = "FLEET_DOMAIN_ERROR"
    kind = ErrorKind.INTERNAL
    retryable = False


class InvalidRequest(FleetDomainError):
    code = "INVALID_REQUEST"
    kind = ErrorKind.INVALID_REQUEST


class ResourceNotFound(FleetDomainError):
    code = "RESOURCE_NOT_FOUND"
    kind = ErrorKind.NOT_FOUND


class StateConflict(FleetDomainError):
    code = "STATE_CONFLICT"
    kind = ErrorKind.CONFLICT


class RepositoryNotManaged(ResourceNotFound):
    code = "REPOSITORY_NOT_MANAGED"


class LocationNotDirectory(InvalidRequest):
    code = "LOCATION_NOT_DIRECTORY"


class FilesystemBrowseError(InvalidRequest):
    code = "FILESYSTEM_BROWSE_ERROR"


class WorkflowNotFound(ResourceNotFound):
    code = "WORKFLOW_NOT_FOUND"


class WorkflowExecutionActive(StateConflict):
    code = "WORKFLOW_EXECUTION_ACTIVE"


class WorkflowExecutionStale(StateConflict):
    code = "WORKFLOW_EXECUTION_STALE"
    retryable = True


class SecurityRunNotFound(ResourceNotFound):
    code = "SECURITY_RUN_NOT_FOUND"


class DurableStateBusy(StateConflict):
    code = "DURABLE_STATE_BUSY"


class DatabaseSchemaMismatch(FleetDomainError):
    code = "DATABASE_SCHEMA_MISMATCH"


class StateMetadataMissing(FleetDomainError):
    code = "STATE_METADATA_MISSING"


class JournalCorruption(FleetDomainError):
    code = "JOURNAL_CORRUPTION"


class InvalidRunTransition(StateConflict):
    code = "INVALID_RUN_TRANSITION"


class RunNotFound(ResourceNotFound):
    code = "RUN_NOT_FOUND"


class OperationNotFound(ResourceNotFound):
    code = "OPERATION_NOT_FOUND"


class CapabilityUnavailable(InvalidRequest):
    code = "CAPABILITY_UNAVAILABLE"


class TargetSelectionError(StateConflict):
    code = "TARGET_SELECTION_ERROR"


class MigrationPreconditionFailed(StateConflict):
    code = "MIGRATION_PRECONDITION_FAILED"


class MigrationSourceUnsupported(InvalidRequest):
    code = "MIGRATION_SOURCE_UNSUPPORTED"


class JournalConflict(StateConflict):
    code = "JOURNAL_CONFLICT"


class ExecutionBusy(StateConflict):
    code = "EXECUTION_BUSY"
    retryable = True


class RuntimeQuiescing(StateConflict):
    code = "RUNTIME_QUIESCING"
    retryable = True




class RuntimeSafetyBlocked(StateConflict):
    code = "RUNTIME_SAFETY_BLOCKED"
    retryable = False


class RuntimeSafetyStale(StateConflict):
    code = "RUNTIME_SAFETY_STALE"
    retryable = True


class DirectEffectQuarantined(StateConflict):
    code = "DIRECT_EFFECT_QUARANTINED"
    retryable = False


class LeaseLost(StateConflict):
    code = "LEASE_LOST"
    retryable = True


class OwnershipLost(LeaseLost):
    code = "OWNERSHIP_LOST"


class RepositoryStateChanged(StateConflict):
    code = "REPOSITORY_STATE_CHANGED"
    retryable = True


class OperationSuperseded(StateConflict):
    code = "OPERATION_SUPERSEDED"


class OperationCancelled(StateConflict):
    code = "OPERATION_CANCELLED"
