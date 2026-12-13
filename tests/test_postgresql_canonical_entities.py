from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import psycopg
import pytest
from psycopg import errors

from core.knowledge_model.execution import ExecutionCost, ExecutionOutcome, ModelExecution, TokenUsage
from core.knowledge_model.knowledge import (
    AtomChange, Concept, ConceptKind, Condition, Evidence, EvidenceRole, KnowledgeAtom,
    Modality, ModelReference, Origin, Proposition, Validation, ValidationStatus,
)
from core.knowledge_model.relations import (
    AtomReference, ConceptReference, Inference, Relationship, RelationshipType,
)
from core.knowledge_model.source import SourceIntegrityError, SourceStatement
from core.knowledge_model.spatial import SpatialMap, SpatialRepresentation
from infrastructure.postgresql.knowledge_repository import KnowledgeRepository
from infrastructure.postgresql.source_repository import SourceRepository


def _change(expected_version=0):
    return AtomChange(
        id=uuid4(), expected_version=expected_version, actor_id=uuid4(), reason="Example record",
    )


def _store_statement(connection, document, source):
    source_repo = SourceRepository(connection)
    fragment = source.capture(0, 8)
    source_repo.register_text_source(document, source, (fragment,))
    statement = SourceStatement(revision_id=source.revision.id, fragment_id=fragment.id)
    source_repo.register_statement(statement)
    return statement


@pytest.fixture
def execution():
    return ModelExecution(
        key="example:run-1", provider="Local test fixture", model_name="Test model",
        model_version="2", configuration_version="config-1", prompt_version="p1",
        started_at=datetime(2026, 12, 13, 10, tzinfo=UTC),
        finished_at=datetime(2026, 12, 13, 10, 0, 1, tzinfo=UTC),
        recorded_at=datetime(2026, 12, 13, 10, 0, 2, tzinfo=UTC),
        outcome=ExecutionOutcome.SUCCEEDED,
        input_refs=("example:prepared-input",),
        output_refs=("example:checked-output",),
        tokens=TokenUsage(input_tokens=30, output_tokens=12, cached_input_tokens=0, other_billable_tokens=2),
        cost=ExecutionCost(amount=Decimal("0.002150"), currency="USD"),
    )


@pytest.fixture
def graph(source_database, document, source, execution):
    with psycopg.connect(source_database, autocommit=True) as connection:
        statement = _store_statement(connection, document, source)
        repository = KnowledgeRepository(connection)
        repository.register_model_execution(execution)
        concept = Concept(key="example:inventory", name="Inventory")
        meta = Concept(key="example:cataloguing", name="Cataloguing", kind=ConceptKind.META_CONCEPT)
        repository.register_concept(concept)
        repository.register_concept(meta)
        premise = KnowledgeAtom(
            key="example:inventory-excerpt", origin=Origin.ORIGINAL_SOURCE,
            proposition=Proposition(subject="Inventory", predicate="have an entry", modality=Modality.DESCRIPTION),
            evidence=(Evidence(statement_id=statement.id),),
        )
        derived = KnowledgeAtom(
            key="example:catalogue-entry", origin=Origin.AI_INFERRED,
            proposition=Proposition(subject="Entry", predicate="appear in the catalogue", modality=Modality.DESCRIPTION),
            evidence=premise.evidence, model=ModelReference(
                name=execution.model_name, version=execution.model_version,
                prompt_version=execution.prompt_version, execution_id=execution.id,
            ),
        )
        repository.save_atom(premise, _change())
        repository.save_atom(derived, _change())
    return statement, concept, meta, premise, derived


def test_each_baseline_relationship_type_round_trips_with_direction_and_scope(source_database, graph):
    statement, concept, _, premise, _ = graph
    with psycopg.connect(source_database, autocommit=True) as connection:
        repository = KnowledgeRepository(connection)
        for relation_type in RelationshipType:
            relationship = Relationship(
                key=f"example:{relation_type.value}", source=AtomReference(atom_id=premise.id, version=1),
                target=ConceptReference(concept_id=concept.id), relationship_type=relation_type,
                origin=Origin.ORIGINAL_SOURCE, evidence=(Evidence(statement_id=statement.id),),
                scope="Example collection", conditions=(Condition(text="During inventory review"),),
            )
            repository.register_relationship(relationship)
            assert repository.get_relationship(relationship.id) == relationship
        types = connection.execute(
            "SELECT record ->> 'relationship_type' FROM esku.relationship"
        ).fetchall()
        assert {kind for (kind,) in types} == {
            "EQUIVALENT_TO", "SIMILAR_TO", "SUPPORTS", "CONTRADICTS", "DEPENDS_ON", "IMPLEMENTS",
            "ELABORATES", "SPECIALIZES", "GENERALIZES", "COMPLEMENTS", "CAUSES", "MITIGATES",
            "SAME_OBJECTIVE", "ANALOGOUS_TO", "PART_OF", "IS_A", "REFERENCES", "DERIVED_FROM",
            "APPLIES_TO",
        }


def test_restored_graph_keeps_exact_relationship_and_premise_versions(
    source_database, restore_database, graph, execution,
):
    statement, concept, _, premise, derived = graph
    premise_v1 = AtomReference(atom_id=premise.id, version=1)
    premise_v2 = AtomReference(atom_id=premise.id, version=2)
    relation = Relationship(
        key="example:evidence-link", source=premise_v1, target=ConceptReference(concept_id=concept.id),
        relationship_type=RelationshipType.SUPPORTS, origin=Origin.AI_EXTRACTED,
        model_execution_id=execution.id, confidence=0.8, evidence=(
            Evidence(statement_id=statement.id),
            Evidence(statement_id=statement.id, role=EvidenceRole.COUNTEREVIDENCE, note="Different scope"),
        ),
    )
    newer_relation = relation.model_copy(update={
        "version": 2, "source": premise_v2, "validation": Validation(status=ValidationStatus.CHECKED),
    })
    inference = Inference(
        key="example:derivation", conclusion=AtomReference(atom_id=derived.id, version=1),
        premises=(premise_v1,), relationship_ids=(relation.id,), model_execution_id=execution.id,
        method="Example derivation",
    )
    spatial_map = SpatialMap(
        key="example:inventory-map", version=1, semantic_space="test embedding space",
        projection_method="test projection", projection_version="1",
    )
    position = SpatialRepresentation(map_id=spatial_map.id, concept_id=concept.id, position=(1.0, 2.0, 3.0))
    with psycopg.connect(source_database, autocommit=True) as connection:
        repository = KnowledgeRepository(connection)
        repository.register_model_execution(execution)
        repository.register_relationship(relation)
        repository.register_inference(inference)
        repository.register_inference(inference)
        repository.save_atom(premise.model_copy(update={"confidence": 0.6}), _change(1))
        repository.register_relationship(newer_relation)
        repository.register_spatial_map(spatial_map, (position,))

    with psycopg.connect(restore_database(source_database), autocommit=True) as connection:
        repository = KnowledgeRepository(connection)
        assert repository.get_relationship(relation.id) == relation
        assert newer_relation.relationship_id == relation.relationship_id
        assert newer_relation.id != relation.id
        assert repository.get_relationship(newer_relation.id) == newer_relation
        assert repository.get_inference(inference.id) == inference
        assert repository.dependent_inference_ids(premise_v1) == (inference.id,)
        assert repository.dependent_inference_ids(premise_v2) == ()
        assert repository.inference_ids_using_relationship(relation.id) == (inference.id,)
        assert repository.inference_ids_using_relationship(newer_relation.id) == ()
        assert repository.get_atom(premise.id, 1).atom == premise
        assert repository.get_atom(derived.id, 1).atom.model.execution_id == execution.id
        stored_execution = repository.get_model_execution(execution.id)
        assert stored_execution == execution
        assert stored_execution.cost.amount.as_tuple() == Decimal("0.002150").as_tuple()
        assert stored_execution.tokens.cached_input_tokens == 0
        assert repository.get_spatial_map(spatial_map.id) == spatial_map
        assert repository.spatial_positions(spatial_map.id) == (position,)
        source_repo = SourceRepository(connection)
        assert source_repo.get_statement(statement.id) == statement
        assert source_repo.get_fragment(statement.fragment_id).revision_id == statement.revision_id
        roles = connection.execute(
            "SELECT role FROM esku.relationship_evidence WHERE relationship_id = %s", (relation.id,),
        ).fetchall()
        assert {role for (role,) in roles} == {"supports", "counterevidence"}


def test_invalid_graph_references_rollback_entire_record(source_database, graph, execution):
    statement, concept, _, premise, derived = graph
    premise_v1 = AtomReference(atom_id=premise.id, version=1)
    absent_premise = AtomReference(atom_id=premise.id, version=99)
    relation = Relationship(
        key="example:missing-evidence", source=premise_v1, target=ConceptReference(concept_id=concept.id),
        relationship_type=RelationshipType.REFERENCES, origin=Origin.ORIGINAL_SOURCE,
        evidence=(Evidence(statement_id=statement.id), Evidence(statement_id=uuid4())),
    )
    invalid_endpoint = relation.model_copy(update={
        "key": "example:missing-endpoint", "source": absent_premise,
    })
    inference = Inference(
        key="example:missing-premise", conclusion=AtomReference(atom_id=derived.id, version=1),
        premises=(premise_v1, absent_premise), method="Example derivation",
    )
    with psycopg.connect(source_database, autocommit=True) as connection:
        repository = KnowledgeRepository(connection)
        for rejected in (relation, invalid_endpoint):
            with pytest.raises(errors.ForeignKeyViolation):
                repository.register_relationship(rejected)
            assert repository.get_relationship(rejected.id) is None
        with pytest.raises(errors.ForeignKeyViolation):
            repository.register_inference(inference)
        assert repository.get_inference(inference.id) is None
        assert repository.dependent_inference_ids(premise_v1) == ()
        incorrect_origin = derived.model_copy(update={
            "model": ModelReference(name=execution.model_name, version="incorrect", execution_id=execution.id),
        })
        with pytest.raises(errors.ForeignKeyViolation):
            repository.save_atom(incorrect_origin, _change(1))
        assert repository.get_atom(derived.id).version == 1


def test_map_versions_are_atomic_and_immutable(source_database, graph):
    _, concept, meta, _, _ = graph
    map_v1 = SpatialMap(
        key="example:map", version=1, semantic_space="example:embeddings-1",
        projection_method="Test projection", projection_version="1",
    )
    map_v2 = map_v1.model_copy(update={"version": 2})
    old = SpatialRepresentation(map_id=map_v1.id, concept_id=concept.id, position=(1.0, 2.0, 3.0))
    meta_position = SpatialRepresentation(map_id=map_v1.id, concept_id=meta.id, position=(2.0, 3.0, 4.0))
    new = old.model_copy(update={"map_id": map_v2.id, "position": (1.0, 2.0, 4.0)})
    absent = new.model_copy(update={"concept_id": uuid4()})
    with psycopg.connect(source_database, autocommit=True) as connection:
        repository = KnowledgeRepository(connection)
        repository.register_spatial_map(map_v1, (old, meta_position))
        repository.register_spatial_map(map_v1, (meta_position, old))
        with pytest.raises(SourceIntegrityError, match="Conflicting positions"):
            repository.register_spatial_map(map_v1, (old,))
        with pytest.raises(errors.ForeignKeyViolation):
            repository.register_spatial_map(map_v2, (new, absent))
        assert repository.get_spatial_map(map_v2.id) is None
        assert repository.spatial_positions(map_v2.id) == ()
        repository.register_spatial_map(map_v2, (new,))
        assert set(repository.spatial_positions(map_v1.id)) == {old, meta_position}
        assert repository.spatial_positions(map_v2.id) == (new,)


def test_migration_preserves_legacy_atom_history(create_database, source_migrations, document, source):
    with psycopg.connect(create_database(), autocommit=True) as connection:
        for migration in source_migrations[:3]:
            connection.execute(migration)
        statement = _store_statement(connection, document, source)
        repository = KnowledgeRepository(connection)
        atom = KnowledgeAtom(
            key="example:legacy-record", origin=Origin.AI_EXTRACTED,
            proposition=Proposition(subject="Entry", predicate="appear in the catalogue", modality=Modality.DESCRIPTION),
            evidence=(Evidence(statement_id=statement.id),),
            model=ModelReference(name="Legacy fixture", version="1"),
        )
        first = repository.save_atom(atom, _change())
        second = repository.save_atom(atom.model_copy(update={"confidence": 0.5}), _change(1))
        connection.execute("UPDATE esku.atom_event SET snapshot = snapshot #- '{model,execution_id}'")
        before = repository.atom_history(atom.id)
        for migration in source_migrations[3:]:
            connection.execute(migration)

        assert repository.atom_history(atom.id) == before
        assert repository.get_atom(atom.id, 1) == first
        assert repository.get_atom(atom.id) == second
        assert connection.execute(
            "SELECT count(*) FROM esku.atom_event WHERE model_execution_id IS NOT NULL",
        ).fetchone() == (0,)
