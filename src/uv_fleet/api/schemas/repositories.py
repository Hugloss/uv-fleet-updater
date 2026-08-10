from pydantic import AwareDatetime, BaseModel, Field

from uv_fleet.core.policy import DEFAULT_EXCLUSION_REASON


class ExcludeRepositoryRequest(BaseModel):
    repository: str
    reason: str = Field(default=DEFAULT_EXCLUSION_REASON, max_length=500)


class IncludeRepositoryRequest(BaseModel):
    repository: str


class ExclusionRecord(BaseModel):
    path: str
    reason: str
    excluded_at: AwareDatetime
