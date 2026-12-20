"""Provider-neutral records of observed model execution and usage."""

from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, NonNegativeInt, StringConstraints, model_validator

from core.knowledge_model.records import IdentifiedRecord, Label, Record, RecordKey, record_id


class ExecutionOutcome(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    UNKNOWN = "unknown"


class TokenUsage(Record):
    input_tokens: NonNegativeInt | None = None
    output_tokens: NonNegativeInt | None = None
    cached_input_tokens: NonNegativeInt | None = None
    other_billable_tokens: NonNegativeInt | None = None
    total_tokens: NonNegativeInt | None = None


class ExecutionCost(Record):
    amount: Annotated[Decimal, Field(ge=0, allow_inf_nan=False)]
    currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]


class ModelExecution(IdentifiedRecord):
    key: RecordKey
    reservation_id: UUID | None = None
    provider: Label
    model_name: Label
    model_version: Label
    configuration_version: Label
    prompt_version: Label | None = None
    started_at: AwareDatetime
    recorded_at: AwareDatetime
    finished_at: AwareDatetime | None = None
    outcome: ExecutionOutcome
    input_refs: tuple[Label, ...] = ()
    output_refs: tuple[Label, ...] = ()
    tokens: TokenUsage | None = None
    cost: ExecutionCost | None = None

    @model_validator(mode="after")
    def check_timestamps(self) -> Self:
        finished = self.finished_at or self.started_at
        if not self.started_at <= finished <= self.recorded_at:
            raise ValueError("Execution timestamps must follow start, finish and record order")
        return self

    @property
    def id(self) -> UUID:
        return record_id("model-execution", self.key)
