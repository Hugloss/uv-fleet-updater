from pydantic import BaseModel, Field, model_validator

from uv_fleet.core.vocabulary import OperationAction
from uv_fleet.core.capability_registry import validate_operation_intent
from uv_fleet.core.models.target import OperationTarget


class FleetRunRequest(BaseModel):
    action: OperationAction
    target: OperationTarget | None = None
    repository_ids: list[str] | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def validate_target_action(self) -> "FleetRunRequest":
        validate_operation_intent(self.action, self.target)
        if self.repository_ids is not None and len(self.repository_ids) != len(set(self.repository_ids)):
            raise ValueError("repository_ids must be unique")
        return self
