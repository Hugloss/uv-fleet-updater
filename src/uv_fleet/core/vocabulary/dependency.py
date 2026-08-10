from enum import StrEnum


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
