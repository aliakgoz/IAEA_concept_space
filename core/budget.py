"""External execution limits, reservation requests and ledger states."""

from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from pydantic import NonNegativeInt, PositiveInt

from core.knowledge_model.execution import ExecutionCost
from core.knowledge_model.records import IdentifiedRecord, Label, Record, RecordKey, record_id


class ExternalBudget(IdentifiedRecord):
    key: RecordKey
    authorized_by: UUID
    provider: Label
    model_name: Label
    model_version: Label
    token_limit: NonNegativeInt
    cost_limit: ExecutionCost

    @property
    def id(self) -> UUID:
        return record_id("external-budget", self.key)


class ReservationRequest(IdentifiedRecord):
    key: RecordKey
    budget_id: UUID
    estimated_tokens: PositiveInt
    estimated_cost: ExecutionCost

    @property
    def id(self) -> UUID:
        return record_id("external-reservation", self.key)


class ReservationStatus(StrEnum):
    RESERVED = "reserved"
    CLAIMED = "claimed"
    SETTLED = "settled"
    RELEASED = "released"


class Reservation(Record):
    request: ReservationRequest
    status: ReservationStatus
    execution_id: UUID | None = None


class BudgetUsage(Record):
    held_tokens: NonNegativeInt
    held_cost: Decimal
    charged_tokens: NonNegativeInt
    charged_cost: Decimal
