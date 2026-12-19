from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from core.knowledge_model.execution import ExecutionCost, ExecutionOutcome, ModelExecution, TokenUsage
from core.knowledge_model.knowledge import Evidence, Origin
from core.knowledge_model.relations import (
    AtomReference, ConceptReference, Inference, Relationship, RelationshipType,
)
from core.knowledge_model.spatial import SpatialRepresentation


def test_execution_preserves_unknown_usage_and_rejects_invalid_measurements():
    execution = ModelExecution(
        key="example:unknown-run",
        provider="example",
        model_name="Example model",
        model_version="1",
        configuration_version="config-1",
        started_at=datetime(2026, 12, 13, 12, tzinfo=UTC),
        recorded_at=datetime(2026, 12, 13, 12, 1, tzinfo=UTC),
        outcome=ExecutionOutcome.UNKNOWN,
    )
    assert ModelExecution.model_validate_json(execution.model_dump_json()) == execution
    assert (execution.tokens, execution.cost, execution.finished_at) == (None, None, None)
    with pytest.raises(ValidationError, match="timestamps"):
        ModelExecution.model_validate({
            **execution.model_dump(), "finished_at": datetime(2026, 12, 13, 12, 2, tzinfo=UTC),
        })
    with pytest.raises(ValidationError):
        TokenUsage(input_tokens=-1)
    with pytest.raises(ValidationError):
        ExecutionCost(amount=Decimal("0.1"), currency="usd")


def test_inference_rejects_direct_cycles_and_duplicate_premises():
    conclusion = AtomReference(atom_id=uuid4(), version=2)
    premise = AtomReference(atom_id=conclusion.atom_id, version=1)
    with pytest.raises(ValidationError, match="own conclusion"):
        Inference(key="example:cycle", conclusion=conclusion, premises=(conclusion,), method="Example")
    with pytest.raises(ValidationError, match="unique"):
        Inference(key="example:duplicate", conclusion=conclusion, premises=(premise, premise), method="Example")
    assert Inference(
        key="example:derived", conclusion=conclusion, premises=(premise,), method="Example"
    ).premises == (premise,)


def test_relationship_requires_evidence_and_model_provenance_for_ai():
    fields = {
        "key": "example:relation",
        "source": ConceptReference(concept_id=uuid4()),
        "target": AtomReference(atom_id=uuid4(), version=1),
        "relationship_type": RelationshipType.SUPPORTS,
    }
    with pytest.raises(ValidationError, match="evidence"):
        Relationship(**fields, origin=Origin.ORIGINAL_SOURCE, evidence=())
    with pytest.raises(ValidationError, match="model execution"):
        Relationship(**fields, origin=Origin.AI_INFERRED, evidence=(Evidence(statement_id=uuid4()),))


@pytest.mark.parametrize("position", [(1.0, 2.0), (float("inf"), 2.0, 3.0)])
def test_visual_position_has_three_finite_coordinates(position):
    with pytest.raises(ValidationError):
        SpatialRepresentation(map_id=uuid4(), concept_id=uuid4(), position=position)
