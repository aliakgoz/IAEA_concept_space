"""Validation and stable identities for canonical records."""

import json
from abc import ABC, abstractmethod
from typing import Annotated
from uuid import UUID, uuid5

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

_NAMESPACE = UUID("45848e70-9152-4a5f-8224-f337096aca36")
RecordKey = Annotated[str, StringConstraints(min_length=1, max_length=512, pattern=r"^\S(?:.*\S)?$")]
Label = Annotated[str, StringConstraints(pattern=r"\S")]
Version = Annotated[int, Field(gt=0)]
Confidence = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]


def record_id(kind: str, *key: str | int) -> UUID:
    name = json.dumps([kind, *key], separators=(",", ":"), ensure_ascii=True)
    return uuid5(_NAMESPACE, name)


class Record(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")


class IdentifiedRecord(Record, ABC):
    @property
    @abstractmethod
    def id(self) -> UUID: ...
