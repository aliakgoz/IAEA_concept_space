from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

import psycopg
import pytest
from psycopg import errors, sql
from pydantic import ValidationError

from core.knowledge_model.knowledge import (
    AtomChange,
    Concept,
    ConceptKind,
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
from core.knowledge_model.source import (
    PlainTextSource,
    SourceDocument,
    SourceIntegrityError,
    SourceSection,
    SourceStatement,
)
from infrastructure.postgresql.knowledge_repository import AtomConflictError, KnowledgeRepository
from infrastructure.postgresql.source_repository import SourceRepository


def _change(expected_version, reason):
    return AtomChange(id=uuid4(), expected_version=expected_version, actor_id=uuid4(), reason=reason)


@pytest.fixture
def statements(source_database, document, make_source):
    anchors = []
    with psycopg.connect(source_database, autocommit=True) as connection:
        sources = SourceRepository(connection)
        for source_document, line in (
            (document, "While inventory is open, the clerk shall not store over 2.050 kg, except sealed teaching samples."),
            (
                SourceDocument(key="example.test:inventory-appendix"),
                "While inventory is closed, the clerk may store teaching samples.",
            ),
        ):
            heading = "Sample inventory\r\n"
            text = heading + line + "\r\n"
            original = text.encode("utf-8")
            revision = make_source(original).revision.model_copy(update={"document_id": source_document.id})
            source = PlainTextSource(revision, original)
            root = source.capture(0, len(text))
            child = source.capture(len(heading), len(heading) + len(line))
            sources.register_text_source(source_document, source, (root, child))
            section = SourceSection(
                revision_id=source.revision.id, key="inventory", fragment_id=root.id,
                reading_order=0, heading="Sample inventory",
            )
            subsection = SourceSection(
                revision_id=source.revision.id, key="inventory/1", fragment_id=child.id,
                parent_id=section.id, reading_order=1, number="1",
            )
            sources.register_section(section)
            sources.register_section(subsection)
            statement = SourceStatement(
                revision_id=source.revision.id, fragment_id=child.id, section_id=subsection.id
            )
            sources.register_statement(statement)
            sources.register_statement(statement)
            anchors.append(statement)
    return tuple(anchors)


@pytest.fixture
def atom(statements):
    return KnowledgeAtom(
        key="example:inventory-limit",
        proposition=Proposition(
            subject="Clerk", predicate="store over", object="sample material",
            modality=Modality.REQUIREMENT, modal_text="shall not", negated=True,
            conditions=(Condition(text="While inventory is open"),),
            exceptions=(Condition(text="Except sealed teaching samples"),),
            quantities=(Quantity(value=Decimal("2.050"), unit="kg"),),
            scope="Training cabinet", context="Inventory guide",
        ),
        origin=Origin.AI_EXTRACTED,
        model=ModelReference(name="Test extractor", version="1", prompt_version="2"),
        applicability="Training inventory",
        regulatory_status="Illustrative",
        confidence=0.8,
        evidence=(
            Evidence(statement_id=statements[0].id),
            Evidence(statement_id=statements[1].id, role=EvidenceRole.COUNTEREVIDENCE, note="Review scope"),
        ),
    )


def test_migration_keeps_original_source_ids_and_outbox_rows(
    create_database, source_migrations, document, source
):
    with psycopg.connect(create_database(), autocommit=True) as connection:
        for migration in source_migrations[:2]:
            connection.execute(migration)
        repository = SourceRepository(connection)
        fragment = source.capture(0, 8)
        repository.register_text_source(document, source, (fragment,))
        for migration in source_migrations[2:]:
            connection.execute(migration)
        assert repository.get_document(document.id) == document
        assert repository.get_revision(source.revision.id) == source.revision
        assert repository.get_fragment(fragment.id) == fragment
        events = connection.execute(
            "SELECT revision_id, atom_event_id, event_type FROM esku.outbox_event"
        ).fetchall()
        assert events == [(source.revision.id, None, "source_revision_registered")]


def test_sections_reject_wrong_revision_and_outside_span(source_database, statements):
    first, second = statements
    with psycopg.connect(source_database, autocommit=True) as connection:
        sources = SourceRepository(connection)
        parent = sources.get_section(sources.get_section(first.section_id).parent_id)
        with pytest.raises(errors.ForeignKeyViolation):
            sources.register_section(SourceSection(
                revision_id=second.revision_id, fragment_id=first.fragment_id, key="wrong-revision",
                reading_order=0,
            ))
        with pytest.raises(SourceIntegrityError, match="outside"):
            sources.register_section(SourceSection(
                revision_id=first.revision_id, fragment_id=parent.fragment_id, key="outside",
                reading_order=2, parent_id=first.section_id,
            ))


def test_atoms_round_trip_many_to_many_statements_and_concepts(source_database, statements, atom):
    inventory = Concept(key="example:inventory", name="Inventory")
    governance = Concept(
        key="example:handling", name="Handling controls", kind=ConceptKind.META_CONCEPT
    )
    atom = atom.model_copy(update={"concept_ids": (inventory.id, governance.id)})
    second = atom.model_copy(update={
        "key": "example:teaching-sample-permission",
        "proposition": Proposition(
            subject="Clerk", predicate="store", object="teaching samples", modality=Modality.PERMISSION,
        ),
        "evidence": (Evidence(statement_id=statements[1].id),),
        "concept_ids": (inventory.id,),
    })
    with psycopg.connect(source_database, autocommit=True) as connection:
        repository = KnowledgeRepository(connection)
        repository.register_concept(inventory)
        repository.register_concept(governance)
        first_saved = repository.save_atom(atom, _change(0, "Record the original inventory limit"))
        second_saved = repository.save_atom(second, _change(0, "Record the distinct permission"))

    with psycopg.connect(source_database, autocommit=True) as connection:
        repository = KnowledgeRepository(connection)
        assert repository.get_atom(atom.id) == first_saved
        assert repository.get_atom(second.id) == second_saved
        assert repository.get_concept(governance.id) == governance
        assert first_saved.atom.proposition.quantities[0].value.as_tuple() == Decimal("2.050").as_tuple()
        assert first_saved.atom.proposition.exceptions == (Condition(text="Except sealed teaching samples"),)
        assert first_saved.atom.proposition.negated
        assert first_saved.atom.origin is Origin.AI_EXTRACTED

        sources = SourceRepository(connection)
        assert sources.get_statement(statements[0].id) == statements[0]
        fragment = sources.get_fragment(statements[0].fragment_id)
        assert fragment.revision_id == statements[0].revision_id
        assert "shall not store over 2.050 kg" in fragment.text
        assert sources.get_revision(statements[0].revision_id).document_id != (
            sources.get_revision(statements[1].revision_id).document_id
        )
        section = sources.get_section(statements[0].section_id)
        assert sources.get_section(section.parent_id).heading == "Sample inventory"

        shared_evidence = connection.execute(
            "SELECT count(*) FROM esku.atom_evidence WHERE statement_id = %s",
            (statements[1].id,),
        ).fetchone()
        shared_concept = connection.execute(
            "SELECT count(*) FROM esku.atom_concept WHERE concept_id = %s", (inventory.id,),
        ).fetchone()
        assert shared_evidence == shared_concept == (2,)


def test_atom_revisions_are_idempotent_and_restorable(source_database, atom):
    initial_change = _change(0, "Record an extracted proposal")
    review_change = _change(1, "Check the statement against its source")
    restored_change = _change(2, "Retain the proposal for another review")
    checked = atom.model_copy(update={
        "validation": Validation(status=ValidationStatus.CHECKED, reviewer_id=review_change.actor_id),
        "model": ModelReference(name="Test extractor", version="2"),
        "evidence": (atom.evidence[0],),
        "confidence": 0.9,
    })
    with psycopg.connect(source_database, autocommit=True) as connection:
        repository = KnowledgeRepository(connection)
        first = repository.save_atom(atom, initial_change)
        second = repository.save_atom(checked, review_change)
        restored = repository.restore_atom(atom.id, 1, restored_change)

        assert repository.save_atom(atom, initial_change) == first
        assert repository.restore_atom(atom.id, 1, restored_change) == restored
        assert repository.get_atom(atom.id, 2) == second
        assert repository.get_atom(atom.id) == restored
        assert restored.version == 3
        assert restored.atom == first.atom
        assert second.atom.model.version == "2"
        assert second.atom.validation.status is ValidationStatus.CHECKED
        assert second.atom.origin is Origin.AI_EXTRACTED
        assert second.atom.evidence != restored.atom.evidence

        with pytest.raises(AtomConflictError, match="already belongs"):
            repository.save_atom(atom, review_change)
        with pytest.raises(AtomConflictError, match="Expected atom version 1, found 3"):
            repository.save_atom(checked, _change(1, "Try a stale review"))
        different_origin = atom.model_copy(update={"origin": Origin.ORIGINAL_SOURCE, "model": None})
        with pytest.raises(AtomConflictError, match="origin"):
            repository.save_atom(different_origin, _change(3, "Try to change provenance"))
        with pytest.raises(ValidationError, match="model provenance"):
            repository.save_atom(atom.model_copy(update={"model": None}), _change(3, "Invalid proposal"))

        history = repository.atom_history(atom.id)
        assert [(event.before_version, event.after_version, event.restored_from_version)
                for event in history] == [(None, 1, None), (1, 2, None), (2, 3, 1)]
        assert history[1].actor_id == review_change.actor_id
        assert history[1].reason == review_change.reason
        events = connection.execute(
            "SELECT atom_event_id FROM esku.outbox_event WHERE atom_event_id IS NOT NULL ORDER BY id"
        ).fetchall()
        assert events == [(initial_change.id,), (review_change.id,), (restored_change.id,)]


def test_atom_write_rolls_back_for_missing_evidence_or_outbox_failure(source_database, atom):
    invalid = atom.model_copy(update={"evidence": (Evidence(statement_id=uuid4()),)})
    with psycopg.connect(source_database, autocommit=True) as connection:
        repository = KnowledgeRepository(connection)
        with pytest.raises(errors.ForeignKeyViolation):
            repository.save_atom(invalid, _change(0, "Reference missing evidence"))
        connection.execute(
            "ALTER TABLE esku.outbox_event ADD CONSTRAINT block_atom_event CHECK (atom_event_id IS NULL)"
        )
        with pytest.raises(errors.CheckViolation, match="block_atom_event"):
            repository.save_atom(atom, _change(0, "Fail after writing the snapshot"))
        for table in ("knowledge_atom", "proposition", "atom_event", "atom_evidence"):
            count = connection.execute(
                sql.SQL("SELECT count(*) FROM esku.{}").format(sql.Identifier(table))
            ).fetchone()
            assert count == (0,)
        assert repository.get_atom(atom.id) is None


def test_only_one_concurrent_edit_can_use_the_same_atom_version(source_database, atom):
    with psycopg.connect(source_database, autocommit=True) as connection:
        KnowledgeRepository(connection).save_atom(atom, _change(0, "Record proposal"))

    ready = Barrier(2, timeout=10)

    def revise(confidence):
        with psycopg.connect(source_database, autocommit=True) as connection:
            ready.wait()
            repository = KnowledgeRepository(connection)
            try:
                return repository.save_atom(
                    atom.model_copy(update={"confidence": confidence}), _change(1, "Check proposal")
                )
            except AtomConflictError:
                return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(revise, (0.6, 0.9)))
    (winner,) = [result for result in results if result is not None]
    assert winner.version == 2
    with psycopg.connect(source_database, autocommit=True) as connection:
        repository = KnowledgeRepository(connection)
        assert repository.get_atom(atom.id) == winner
        assert len(repository.atom_history(atom.id)) == 2


def test_restore_database_retains_atom_and_source_history(source_database, restore_database, atom):
    change = _change(0, "Record an extracted proposition")
    with psycopg.connect(source_database, autocommit=True) as connection:
        repository = KnowledgeRepository(connection)
        first = repository.save_atom(atom, change)
        revised = repository.save_atom(
            atom.model_copy(update={"confidence": 0.5}), _change(1, "Record remaining uncertainty")
        )
        history = repository.atom_history(atom.id)

    with psycopg.connect(restore_database(source_database), autocommit=True) as connection:
        repository = KnowledgeRepository(connection)
        assert repository.atom_history(atom.id) == history
        assert repository.get_atom(atom.id, 1) == first
        assert repository.get_atom(atom.id) == revised
        sources = SourceRepository(connection)
        for evidence in first.atom.evidence:
            statement = sources.get_statement(evidence.statement_id)
            assert sources.get_fragment(statement.fragment_id).revision_id == statement.revision_id
