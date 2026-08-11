from enum import StrEnum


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




class FleetRunTerminalIntent(StrEnum):
    COMPLETE = "COMPLETE"
    CANCEL = "CANCEL"
    FAIL = "FAIL"


class FleetRunFailureStage(StrEnum):
    SUBMISSION = "SUBMISSION"
    EXECUTION = "EXECUTION"
    RECOVERY = "RECOVERY"


class FleetRunEventType(StrEnum):
    RUN_ADMITTED = "RUN_ADMITTED"
    RUN_STARTED = "RUN_STARTED"
    REPOSITORY_CLAIMED = "REPOSITORY_CLAIMED"
    REPOSITORY_EFFECT_STARTED = "REPOSITORY_EFFECT_STARTED"
    REPOSITORY_COMPLETED = "REPOSITORY_COMPLETED"
    RUN_CANCEL_REQUESTED = "RUN_CANCEL_REQUESTED"
    RUN_COMPLETED = "RUN_COMPLETED"
    RUN_CANCELLED = "RUN_CANCELLED"
    RUN_FAILED = "RUN_FAILED"
