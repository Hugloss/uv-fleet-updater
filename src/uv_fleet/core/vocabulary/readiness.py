from enum import StrEnum


class ReadinessCheckState(StrEnum):
    NOT_CHECKED = "NOT_CHECKED"
    READY = "READY"
    NOT_READY = "NOT_READY"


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
