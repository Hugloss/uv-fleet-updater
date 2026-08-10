from __future__ import annotations


class FleetDomainError(Exception):
    """Base class for expected domain failures that cross service/API boundaries."""

    code = "FLEET_DOMAIN_ERROR"
    retryable = False


class InvalidRequest(FleetDomainError):
    code = "INVALID_REQUEST"


class ResourceNotFound(FleetDomainError):
    code = "RESOURCE_NOT_FOUND"


class StateConflict(FleetDomainError):
    code = "STATE_CONFLICT"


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


class InvalidRunTransition(FleetDomainError):
    code = "INVALID_RUN_TRANSITION"


class RunNotFound(FleetDomainError):
    code = "RUN_NOT_FOUND"


class OperationNotFound(FleetDomainError):
    code = "OPERATION_NOT_FOUND"


class CapabilityUnavailable(FleetDomainError):
    code = "CAPABILITY_UNAVAILABLE"


class TargetSelectionError(FleetDomainError):
    code = "TARGET_SELECTION_ERROR"


class JournalConflict(FleetDomainError):
    code = "JOURNAL_CONFLICT"


class ExecutionBusy(FleetDomainError):
    code = "EXECUTION_BUSY"
    retryable = True


class LeaseLost(FleetDomainError):
    code = "LEASE_LOST"
    retryable = True


class OwnershipLost(LeaseLost):
    code = "OWNERSHIP_LOST"


class OperationSuperseded(FleetDomainError):
    code = "OPERATION_SUPERSEDED"


class OperationCancelled(FleetDomainError):
    code = "OPERATION_CANCELLED"
