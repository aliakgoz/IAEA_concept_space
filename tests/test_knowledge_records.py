from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from core.knowledge_model.knowledge import (
    Condition,
    Evidence,
    EvidenceRole,
    KnowledgeAtom,
    Modality,
    ModelReference,
    Origin,
    Proposition,
    Quantity,
    Validation,
    ValidationStatus,
)


def test_proposition_round_trip_preserves_scope_modality_and_quantity():
    proposition = Proposition(
        subject="Laboratory assistant",
        predicate="store more than",
        object="sample material",
        modality=Modality.REQUIREMENT,
        modal_text="shall not",
        negated=True,
        conditions=(Condition(text="While inventory is open"),),
        exceptions=(Condition(text="Except tagged teaching samples"),),
        quantities=(Quantity(value=Decimal("2.050"), unit="kg", qualifier="upper bound"),),
        scope="Training laboratory",
        context="Daily inventory procedure",
        limitations=("Applies to the main cabinet",),
    )
    restored = Proposition.model_validate_json(proposition.model_dump_json())
    assert restored == proposition
    assert restored.quantities[0].value.as_tuple() == Decimal("2.050").as_tuple()
    assert restored.id == proposition.id
    assert proposition.model_copy(update={"negated": False}).id != proposition.id
    assert proposition.model_copy(update={"modality": Modality.RECOMMENDATION}).id != proposition.id


def test_atom_keeps_origin_separate_from_validation_and_counterevidence():
    statement_id = uuid4()
    atom = KnowledgeAtom(
        key="example:sample-storage",
        proposition=Proposition(
            subject="Cabinet", predicate="hold samples", modality=Modality.DESCRIPTION
        ),
        origin=Origin.AI_EXTRACTED,
        model=ModelReference(name="Test extractor", version="1"),
        validation=Validation(status=ValidationStatus.EXPERT_VERIFIED, reviewer_id=uuid4()),
        confidence=0.7,
        evidence=(
            Evidence(statement_id=statement_id, role=EvidenceRole.COUNTEREVIDENCE),
            Evidence(statement_id=statement_id),
        ),
    )
    restored = KnowledgeAtom.model_validate_json(atom.model_dump_json())
    assert restored == atom
    assert restored.origin is Origin.AI_EXTRACTED
    assert restored.validation.status is ValidationStatus.EXPERT_VERIFIED
    assert restored.confidence == 0.7
    assert {item.role for item in restored.evidence} == set(EvidenceRole)
    with pytest.raises(ValidationError, match="reviewer"):
        Validation(status=ValidationStatus.EXPERT_VERIFIED)


def test_atom_rejects_missing_provenance_or_duplicate_evidence():
    proposition = Proposition(
        subject="Cabinet", predicate="hold samples", modality=Modality.DESCRIPTION
    )
    evidence = Evidence(statement_id=uuid4())
    with pytest.raises(ValidationError, match="model provenance"):
        KnowledgeAtom(
            key="example:sample-storage", proposition=proposition,
            origin=Origin.AI_INFERRED, evidence=(evidence,),
        )
    with pytest.raises(ValidationError, match="evidence role once"):
        KnowledgeAtom(
            key="example:sample-storage", proposition=proposition,
            origin=Origin.ORIGINAL_SOURCE, evidence=(evidence, evidence),
        )
