"""Typed propositions, source evidence and atom change records."""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Self
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from core.knowledge_model.records import IdentifiedRecord, Label, Record, RecordKey, record_id

_Version = Annotated[int, Field(gt=0)]
_Confidence = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]


class Modality(StrEnum):
    REQUIREMENT = "requirement"
    RECOMMENDATION = "recommendation"
    PERMISSION = "permission"
    DESCRIPTION = "description"


class Condition(IdentifiedRecord):
    text: Label

    @property
    def id(self) -> UUID:
        return record_id("condition", self.text)


class Quantity(Record):
    value: Annotated[Decimal, Field(allow_inf_nan=False)]
    unit: Label | None = None
    qualifier: Label | None = None


class Proposition(IdentifiedRecord):
    subject: Label
    predicate: Label
    object: Label | None = None
    modality: Modality
    modal_text: Label | None = None
    negated: bool = False
    conditions: tuple[Condition, ...] = ()
    exceptions: tuple[Condition, ...] = ()
    quantities: tuple[Quantity, ...] = ()
    scope: Label | None = None
    context: Label | None = None
    limitations: tuple[Label, ...] = ()

    @property
    def id(self) -> UUID:
        return record_id("proposition-v1", self.model_dump_json())


class ConceptKind(StrEnum):
    CONCEPT = "concept"
    META_CONCEPT = "meta_concept"


class Concept(IdentifiedRecord):
    key: RecordKey
    name: Label
    kind: ConceptKind = ConceptKind.CONCEPT
    definition: Label | None = None
    aliases: tuple[Label, ...] = ()

    @property
    def id(self) -> UUID:
        return record_id("concept", self.key)


class Origin(StrEnum):
    ORIGINAL_SOURCE = "original_source"
    AI_EXTRACTED = "ai_extracted"
    AI_INFERRED = "ai_inferred"


class ValidationStatus(StrEnum):
    PROPOSED = "proposed"
    CHECKED = "checked"
    EXPERT_VERIFIED = "expert_verified"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"
    INVALIDATED = "invalidated"


class Validation(Record):
    status: ValidationStatus = ValidationStatus.PROPOSED
    reviewer_id: UUID | None = None
    note: Label | None = None

    @model_validator(mode="after")
    def require_expert_review_identity(self) -> Self:
        if self.status is ValidationStatus.EXPERT_VERIFIED and self.reviewer_id is None:
            raise ValueError("Expert verification requires a reviewer identity")
        return self


class ModelReference(Record):
    name: Label
    version: Label
    prompt_version: Label | None = None


class EvidenceRole(StrEnum):
    SUPPORTS = "supports"
    COUNTEREVIDENCE = "counterevidence"


class Evidence(Record):
    statement_id: UUID
    role: EvidenceRole = EvidenceRole.SUPPORTS
    note: Label | None = None


class KnowledgeAtom(IdentifiedRecord):
    key: RecordKey
    proposition: Proposition
    origin: Origin
    evidence: Annotated[tuple[Evidence, ...], Field(min_length=1)]
    concept_ids: tuple[UUID, ...] = ()
    validation: Validation = Field(default_factory=Validation)
    confidence: _Confidence | None = None
    applicability: Label | None = None
    regulatory_status: Label | None = None
    model: ModelReference | None = None

    @field_validator("evidence")
    @classmethod
    def canonical_evidence_order(cls, evidence: tuple[Evidence, ...]) -> tuple[Evidence, ...]:
        keys = {(item.statement_id, item.role) for item in evidence}
        if len(keys) != len(evidence):
            raise ValueError("Each statement can have each evidence role once per atom version")
        return tuple(sorted(evidence, key=lambda item: (item.statement_id, item.role)))

    @field_validator("concept_ids")
    @classmethod
    def canonical_concept_order(cls, concept_ids: tuple[UUID, ...]) -> tuple[UUID, ...]:
        return tuple(sorted(set(concept_ids)))

    @model_validator(mode="after")
    def check_model_provenance(self) -> Self:
        if (self.origin is Origin.ORIGINAL_SOURCE) != (self.model is None):
            raise ValueError("AI-derived atoms require model provenance. Original-source atoms use their source")
        return self

    @property
    def id(self) -> UUID:
        return record_id("atom", self.key)


class AtomChange(Record):
    """Use the same ID and payload to retry one request."""

    id: UUID
    expected_version: Annotated[int, Field(ge=0)]
    actor_id: UUID
    reason: Label


class AtomVersion(Record):
    version: _Version
    atom: KnowledgeAtom


class AtomEvent(Record):
    id: UUID
    atom_id: UUID
    before_version: _Version | None
    after_version: _Version
    restored_from_version: _Version | None
    actor_id: UUID
    reason: Label
    recorded_at: datetime
