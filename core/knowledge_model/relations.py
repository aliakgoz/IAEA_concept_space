"""Directed relationships and version-specific inference dependencies."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import Field, model_validator

from core.knowledge_model.knowledge import Condition, EvidenceSet, Origin, Validation
from core.knowledge_model.records import (
    Confidence, IdentifiedRecord, Label, Record, RecordKey, Version, record_id,
)


class ConceptReference(Record):
    kind: Literal["concept"] = "concept"
    concept_id: UUID


class AtomReference(Record):
    kind: Literal["atom"] = "atom"
    atom_id: UUID
    version: Version


Endpoint = Annotated[ConceptReference | AtomReference, Field(discriminator="kind")]


class RelationshipType(StrEnum):
    EQUIVALENT_TO = "EQUIVALENT_TO"
    SIMILAR_TO = "SIMILAR_TO"
    SUPPORTS = "SUPPORTS"
    CONTRADICTS = "CONTRADICTS"
    DEPENDS_ON = "DEPENDS_ON"
    IMPLEMENTS = "IMPLEMENTS"
    ELABORATES = "ELABORATES"
    SPECIALIZES = "SPECIALIZES"
    GENERALIZES = "GENERALIZES"
    COMPLEMENTS = "COMPLEMENTS"
    CAUSES = "CAUSES"
    MITIGATES = "MITIGATES"
    SAME_OBJECTIVE = "SAME_OBJECTIVE"
    ANALOGOUS_TO = "ANALOGOUS_TO"
    PART_OF = "PART_OF"
    IS_A = "IS_A"
    REFERENCES = "REFERENCES"
    DERIVED_FROM = "DERIVED_FROM"
    APPLIES_TO = "APPLIES_TO"


class Relationship(IdentifiedRecord):
    """One immutable version of a source-backed relationship."""

    key: RecordKey
    version: Version = 1
    source: Endpoint
    target: Endpoint
    relationship_type: RelationshipType
    origin: Origin
    evidence: EvidenceSet
    scope: Label | None = None
    conditions: tuple[Condition, ...] = ()
    confidence: Confidence | None = None
    validation: Validation = Field(default_factory=Validation)
    model_execution_id: UUID | None = None

    @model_validator(mode="after")
    def require_model_provenance(self) -> Self:
        if self.origin is Origin.RULE_EXTRACTED:
            raise ValueError("Rule extraction currently applies to atoms only")
        if self.origin is not Origin.ORIGINAL_SOURCE and self.model_execution_id is None:
            raise ValueError("An AI relationship requires a model execution reference")
        return self

    @property
    def relationship_id(self) -> UUID:
        return record_id("relationship", self.key)

    @property
    def id(self) -> UUID:
        return record_id("relationship-version", str(self.relationship_id), self.version)


class RelationshipChange(Record):
    """Use the same request ID and expected version for an identical retry."""

    id: UUID
    expected_version: Annotated[int, Field(ge=0)]
    actor_id: UUID
    reason: Label


class RelationshipEvent(Record):
    """Audit metadata for one immutable version, including pre-audit imports."""

    version_id: UUID
    relationship_key: RecordKey
    change_id: UUID | None
    before_version: Version | None
    after_version: Version
    restored_from_version: Version | None
    actor_id: UUID | None
    actor_login: str | None
    reason: Label | None
    recorded_at: datetime | None

    @property
    def legacy(self) -> bool:
        return self.change_id is None


class Inference(IdentifiedRecord):
    """A recorded derivation with exact input and conclusion versions."""

    key: RecordKey
    conclusion: AtomReference
    premises: Annotated[tuple[AtomReference, ...], Field(min_length=1)]
    method: Label
    relationship_ids: tuple[UUID, ...] = ()
    model_execution_id: UUID | None = None
    confidence: Confidence | None = None
    validation: Validation = Field(default_factory=Validation)

    @model_validator(mode="after")
    def check_dependencies(self) -> Self:
        premises = set(self.premises)
        if self.conclusion in premises:
            raise ValueError("An inference cannot depend on its own conclusion version")
        if len(premises) != len(self.premises):
            raise ValueError("An inference premise version must be unique")
        if len(set(self.relationship_ids)) != len(self.relationship_ids):
            raise ValueError("An inference relationship version must be unique")
        return self

    @property
    def id(self) -> UUID:
        return record_id("inference", self.key)
