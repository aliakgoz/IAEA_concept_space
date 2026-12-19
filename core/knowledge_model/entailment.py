"""A source-bound pair and its two independent classification directions."""

import hashlib
import json
import math
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from core.knowledge_model.records import Confidence, Label, Record, RecordKey

Sentence = Annotated[str, StringConstraints(min_length=1, max_length=2048, pattern=r"\S")]
Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Direction = Literal["entailment", "neutral", "contradiction", "uncertain"]
Relation = Literal["equivalent", "forward", "reverse", "conflict", "hold"]


def fingerprint(value) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


class Context(Record):
    """The controller supplies these references. Null means unknown, never global."""

    edition: RecordKey | None
    authority: RecordKey | None
    jurisdiction: RecordKey | None
    status: RecordKey | None
    applicability: RecordKey | None
    section: RecordKey | None
    definitions: RecordKey | None


class Claim(Record):
    text: Sentence
    revision: UUID
    statements: tuple[UUID, ...] = Field(min_length=1, max_length=64)
    context: Context

    @model_validator(mode="after")
    def bounded(self) -> Self:
        if len(set(self.statements)) != len(self.statements) or not self.text.isprintable():
            raise ValueError("Expected a single printable claim and distinct ordered evidence")
        return self

    @property
    def digest(self) -> str:
        return fingerprint(self.model_dump(mode="json"))


class Distribution(Record):
    entailment: Confidence
    neutral: Confidence
    contradiction: Confidence

    @model_validator(mode="after")
    def normalized(self) -> Self:
        if not math.isclose(sum(self.model_dump().values()), 1.0, abs_tol=1e-6):
            raise ValueError("Invalid label probabilities")
        return self

    def peak(self, minimum: float) -> Direction:
        if not 0.5 < minimum <= 1:
            raise ValueError("Require a unique majority")
        for label in ("entailment", "neutral", "contradiction"):
            if getattr(self, label) >= minimum:
                return label
        return "uncertain"


class Votes(Record):
    left: Digest
    right: Digest
    profile: Digest
    forward: Distribution
    reverse: Distribution


class Assessment(Record):
    """A review suggestion only. No validation or publication authority."""

    votes: Votes
    minimum: Confidence
    candidate: Relation
    reasons: tuple[Label, ...]
