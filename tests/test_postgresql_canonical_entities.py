import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

import psycopg
import pytest
from psycopg import errors
from psycopg.types.json import Jsonb

from core.knowledge_model.execution import ExecutionCost, ExecutionOutcome, ModelExecution, TokenUsage
from core.knowledge_model.knowledge import (
    AtomChange, Concept, ConceptKind, Condition, Evidence, EvidenceRole, KnowledgeAtom,
    Modality, ModelReference, Origin, Proposition, Validation, ValidationStatus,
)
from core.knowledge_model.relations import (
    AtomReference, ConceptReference, Inference, Relationship, RelationshipChange, RelationshipType,
)
from core.knowledge_model.source import SourceIntegrityError, SourceStatement
from core.knowledge_model.spatial import SpatialMap, SpatialRepresentation
from infrastructure import review_relationship
from infrastructure.postgresql.knowledge_repository import KnowledgeRepository, RelationshipConflictError
from infrastructure.postgresql.services import Service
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


def _edit(expected, actor=None):
    return RelationshipChange(
        id=uuid4(), expected_version=expected, actor_id=actor or uuid4(), reason="Review test evidence",
    )


@pytest.fixture
def linked(graph, execution):
    statement, concept, _, premise, _ = graph
    return Relationship(
        key="test:review", source=AtomReference(atom_id=premise.id, version=1),
        target=ConceptReference(concept_id=concept.id), relationship_type=RelationshipType.SUPPORTS,
        scope="Training only", conditions=(Condition(text="While open"),),
        origin=Origin.AI_EXTRACTED, model_execution_id=execution.id, confidence=0.8,
        validation=Validation(status=ValidationStatus.CHECKED),
        evidence=(
            Evidence(statement_id=statement.id),
            Evidence(statement_id=statement.id, role=EvidenceRole.COUNTEREVIDENCE, note="Exception"),
        ),
    )


def test_restore_preserves_history_evidence_and_exact_inference(
    source_database, restore_database, linked, graph, execution,
):
    original = linked
    second = original.model_copy(update={
        "version": 2, "relationship_type": RelationshipType.CONTRADICTS,
        "validation": Validation(status=ValidationStatus.PROPOSED), "scope": "Revised",
        "confidence": 0.4, "evidence": (original.evidence[0],),
    })
    changes = [_edit(i) for i in range(3)]
    inference = Inference(
        key="test:pinned", conclusion=AtomReference(atom_id=graph[4].id, version=1),
        premises=(original.source,), relationship_ids=(second.id,), model_execution_id=execution.id,
        method="Example",
    )
    with psycopg.connect(source_database, autocommit=True) as db:
        repo = KnowledgeRepository(db)
        repo.save_relationship(original, changes[0])
        repo.save_relationship(second, changes[1])
        repo.register_inference(inference)
        restored = repo.restore_relationship(original.key, 1, changes[2])
        assert restored == original.model_copy(update={"version": 3})
        assert repo.restore_relationship(original.key, 1, changes[2]) == restored
        assert repo.save_relationship(original, changes[0]) == original
        assert repo.relationship_version(original.key) == restored
        history = repo.relationship_history(original.key)
        assert [event.change_id for event in history] == [change.id for change in changes]
        assert [event.actor_id for event in history] == [change.actor_id for change in changes]
        assert [event.version_id for event in history] == [original.id, second.id, restored.id]
        assert [event.before_version for event in history] == [None, 1, 2]
        assert [event.restored_from_version for event in history] == [None, None, 1]
        assert all(e.actor_login and e.recorded_at and e.reason == changes[0].reason for e in history)
        with pytest.raises(RelationshipConflictError):
            repo.save_relationship(restored, changes[2])
        with pytest.raises(RelationshipConflictError):
            repo.restore_relationship(original.key, 2, changes[2])
        with pytest.raises(RelationshipConflictError):
            repo.save_relationship(second, changes[1].model_copy(update={"reason": "Other cause"}))
        with pytest.raises(RelationshipConflictError):
            repo.save_relationship(original.model_copy(update={"confidence": 0.1}), changes[0])
        with pytest.raises(RelationshipConflictError):
            repo.save_relationship(second.model_copy(update={"key": "other:key"}), changes[1])
    with psycopg.connect(restore_database(source_database), autocommit=True) as db:
        repo = KnowledgeRepository(db)
        assert repo.relationship_history(original.key) == history
        assert repo.relationship_version(original.key, 1) == original
        assert repo.get_relationship(restored.id) == restored
        assert repo.get_inference(inference.id) == inference
        assert repo.inference_ids_using_relationship(second.id) == (inference.id,)
        assert repo.inference_ids_using_relationship(restored.id) == ()
        assert repo.get_model_execution(restored.model_execution_id) == execution
        assert db.execute(
            "SELECT count(*) FROM esku.relationship_evidence WHERE relationship_id = %s", (restored.id,)
        ).fetchone() == (2,)
        assert db.execute(
            "SELECT count(*) FROM esku.outbox_event WHERE relationship_id IS NOT NULL"
        ).fetchone() == (3,)


def test_competing_relationship_edits_and_identical_retries(source_database, linked):
    with psycopg.connect(source_database, autocommit=True) as db:
        KnowledgeRepository(db).save_relationship(linked, _edit(0))
    barrier = Barrier(2, timeout=10)

    def submit(change):
        with psycopg.connect(source_database, autocommit=True) as db:
            next_version = linked.model_copy(update={"version": change.expected_version + 1})
            barrier.wait()
            try:
                return KnowledgeRepository(db).save_relationship(next_version, change)
            except RelationshipConflictError:
                return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        competing = list(pool.map(submit, [_edit(1), _edit(1)]))
        assert competing.count(None) == 1
        repeated = list(pool.map(submit, [_edit(2)] * 2))
        assert repeated[0] == repeated[1] == linked.model_copy(update={"version": 3})
    with psycopg.connect(source_database, autocommit=True) as db:
        assert len(KnowledgeRepository(db).relationship_history(linked.key)) == 3


def test_relationship_edit_rolls_back_on_missing_evidence_or_event_failure(source_database, linked):
    with psycopg.connect(source_database, autocommit=True) as db:
        repo = KnowledgeRepository(db)
        repo.register_relationship(linked)
        change = _edit(1)
        proposed = linked.model_copy(update={"version": 2})
        broken = proposed.model_copy(update={"evidence": (Evidence(statement_id=uuid4()),)})
        with pytest.raises(errors.ForeignKeyViolation):
            repo.save_relationship(broken, change)
        db.execute(
            "ALTER TABLE esku.outbox_event ADD CONSTRAINT reject_relationship "
            "CHECK (relationship_id IS NULL) NOT VALID"
        )
        with pytest.raises(errors.CheckViolation):
            repo.save_relationship(proposed, change)
        assert repo.get_relationship(proposed.id) is None
        assert len(repo.relationship_history(linked.key)) == 1
        db.execute("ALTER TABLE esku.outbox_event DROP CONSTRAINT reject_relationship")
        assert repo.save_relationship(proposed, change) == proposed
        assert db.execute(
            "SELECT count(*) FROM esku.outbox_event WHERE relationship_id = %s", (proposed.id,)
        ).fetchone() == (1,)


def test_authenticated_changes_reject_forged_actor_and_restore(service_factory, linked):
    principal, service = service_factory(Service.KNOWLEDGE)
    _, other = service_factory(Service.KNOWLEDGE)
    initial = _edit(0, principal)
    with service.connect(Service.KNOWLEDGE) as db:
        repo = KnowledgeRepository(db)
        with pytest.raises(errors.InsufficientPrivilege):
            repo.save_relationship(linked, _edit(0))
        repo.save_relationship(linked, initial)
        second = linked.model_copy(update={"version": 2, "evidence": (linked.evidence[0],)})
        with pytest.raises(errors.CheckViolation):
            repo.register_relationship(second)
        repo.save_relationship(second, _edit(1, principal))
        with pytest.raises(errors.CheckViolation):
            db.execute(
                "INSERT INTO esku.relationship_evidence VALUES (%s, %s, %s)",
                (second.id, linked.evidence[1].statement_id, linked.evidence[1].role.value),
            )
        false_copy = second.model_copy(update={"version": 3})
        with pytest.raises(errors.CheckViolation):
            db.execute(
                "INSERT INTO esku.relationship "
                "(id, record, change_id, actor_id, change_reason, restored_from_version) "
                "VALUES (%s, %s, %s, %s, 'Wrong snapshot', 1)",
                (false_copy.id, Jsonb(false_copy.model_dump(mode="json")), uuid4(), principal),
            )
        repo.restore_relationship(linked.key, 1, _edit(2, principal))
        assert all(e.actor_id == principal for e in repo.relationship_history(linked.key))
        with pytest.raises(errors.InsufficientPrivilege):
            db.execute("UPDATE esku.relationship SET change_reason='altered'")
    with other.connect(Service.KNOWLEDGE) as db:
        with pytest.raises(PermissionError):
            KnowledgeRepository(db).save_relationship(linked, initial)


def test_migration_keeps_sparse_legacy_versions_and_unknown_metadata(
    create_database, source_migrations, document, source,
):
    with psycopg.connect(create_database(), autocommit=True) as db:
        for step in source_migrations[:7]:
            db.execute(step)
        source_ref = _store_statement(db, document, source)
        repo = KnowledgeRepository(db)
        left, right = Concept(key="test:left", name="Left"), Concept(key="test:right", name="Right")
        repo.register_concept(left)
        repo.register_concept(right)
        original = Relationship(
            key="test:history", origin=Origin.ORIGINAL_SOURCE, source=ConceptReference(concept_id=left.id),
            target=ConceptReference(concept_id=right.id), relationship_type=RelationshipType.REFERENCES,
            evidence=(Evidence(statement_id=source_ref.id),),
        )
        repo.register_relationship(original)
        repo.register_relationship(original.model_copy(update={"version": 3, "scope": "New scope"}))
        prior = db.execute("SELECT id, relationship_id FROM esku.outbox_event ORDER BY id").fetchall()
        for step in source_migrations[7:]:
            db.execute(step)
        assert db.execute("SELECT id, relationship_id FROM esku.outbox_event ORDER BY id").fetchall() == prior
        history = repo.relationship_history(original.key)
        assert [event.before_version for event in history] == [None, 1]
        assert all(e.legacy and e.actor_id is None and e.actor_login is None and e.reason is None
                   and e.recorded_at is None for e in history)
        assert repo.relationship_version(original.key, 1) == original
        with pytest.raises(errors.CheckViolation):
            repo.register_relationship(original.model_copy(update={"version": 2}))
        with pytest.raises(RelationshipConflictError):
            repo.restore_relationship(original.key, 2, _edit(3))
        assert repo.restore_relationship(original.key, 1, _edit(3)).version == 4


def test_incomplete_relationship_evidence_cannot_commit(service_factory, linked):
    _, writer = service_factory(Service.KNOWLEDGE)
    with writer.connect(Service.KNOWLEDGE) as db:
        with pytest.raises(errors.CheckViolation, match="Incomplete relationship evidence"):
            with db.transaction():
                db.execute(
                    "INSERT INTO esku.relationship (id, record) VALUES (%s, %s)",
                    (linked.id, Jsonb(linked.model_dump(mode="json"))),
                )
                db.execute(
                    "INSERT INTO esku.relationship_evidence VALUES (%s, %s, %s)",
                    (linked.id, linked.evidence[0].statement_id, linked.evidence[0].role.value),
                )
        assert KnowledgeRepository(db).get_relationship(linked.id) is None


def test_internal_review_shows_changes_and_exact_atom_provenance(
    graph, linked, service_factory, monkeypatch, capsys,
):
    principal, writer = service_factory(Service.KNOWLEDGE)
    _, reader = service_factory(Service.READER)
    with writer.connect(Service.KNOWLEDGE) as db:
        repo = KnowledgeRepository(db)
        premise = graph[3]
        updated = premise.model_copy(update={
            "proposition": premise.proposition.model_copy(update={"scope": "Training archive"}),
            "regulatory_status": "Non-binding example", "applicability": "Local test",
            "confidence": 0.3, "validation": Validation(status=ValidationStatus.CHECKED),
        })
        repo.save_atom(updated, _change(1).model_copy(update={"actor_id": principal}))
        repo.save_relationship(linked, _edit(0, principal))
        next_version = linked.model_copy(update={
            "version": 2, "source": AtomReference(atom_id=premise.id, version=2),
            "confidence": 0.6, "scope": "Training archive",
        })
        repo.save_relationship(next_version, _edit(1, principal))
        repo.restore_relationship(linked.key, 1, _edit(2, principal))
    with pytest.raises(PermissionError):
        review_relationship.review(reader, next_version.id)
    with pytest.raises(LookupError):
        review_relationship.review(writer, uuid4())
    initial = review_relationship.review(writer, linked.id)
    assert initial["before"] is None and initial["changed_fields"] is None
    monkeypatch.setenv("ESKU_KNOWLEDGE_DSN", writer.dsn.get_secret_value())
    monkeypatch.setattr(sys, "argv", ["review_relationship", str(next_version.id)])
    review_relationship.main()
    report = json.loads(capsys.readouterr().out)
    assert report["event"]["actor_id"] == str(principal)
    assert report["event"]["after_version"] == 2
    assert report["before"]["fields"]["source"]["provenance"]["regulatory_status"] is None
    assert report["changed_fields"] == ["confidence", "scope", "source"]
    after = report["after"]["fields"]
    assert after["origin"] == "ai_extracted" and after["confidence"] == 0.6
    assert after["source"]["provenance"] == {
        "origin": "original_source", "validation": "checked", "scope": "Training archive",
        "applicability": "Local test", "regulatory_status": "Non-binding example", "confidence": 0.3,
    }
    assert {row["role"] for row in after["evidence"]} == {"supports", "counterevidence"}
