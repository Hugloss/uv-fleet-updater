from enum import StrEnum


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


class WorkflowFailureStage(StrEnum):
    FLEET_RUN = "FLEET_RUN"
    ADMISSION = "ADMISSION"
    ADVANCE = "ADVANCE"
