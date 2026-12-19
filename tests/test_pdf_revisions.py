"""Evidence, application scope, supersession and selective work on authorized fixtures."""

import os
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from uuid import uuid4

import psycopg
import pytest
from psycopg import errors, sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from pydantic import SecretStr

from core.knowledge_model.bibliography import Citation
from core.knowledge_model.knowledge import (
    AtomChange, Concept, Evidence, EvidenceRole, KnowledgeAtom, Modality, Origin, Proposition,
    ValidationStatus,
)
from core.knowledge_model.pdf import compare_lines
from core.knowledge_model.relations import (
    AtomReference, ConceptReference, Inference, Relationship, RelationshipType,
)
from core.knowledge_model.source import (
    OriginalContent, Permission, SourceDocument, SourceIntegrityError, SourceRights,
)
from core.source_traceability.archive import SourceAccessDenied
from core.source_traceability import revisions
from evaluation.layout_reference import Line, make_document
from evaluation.structure_reference import example as structured_pdf
from evaluation.revision_reference import EDITIONS, ORIGINAL, REFLOWED, REVISED
from infrastructure.object_storage.s3 import S3OriginalStore
from infrastructure.pdf_import import approve_pdf, import_pdf, read_order, read_pdf, withdraw_pdf
from infrastructure.pdf_revisions import Supersession, compare_pdf, revision_history, supersede_pdf
from infrastructure.pdf_search import search_pdf
from infrastructure.postgresql.knowledge_repository import KnowledgeRepository
from infrastructure.postgresql.services import Service, ServiceDatabase
from infrastructure.postgresql.source_repository import SourceRepository
from infrastructure.publications import register

pytestmark = pytest.mark.skipif(not os.environ.get("ESKU_PDF_PYTHON"), reason="PDF integration")
CITATION = Citation(code="REV-1", title="Archive procedure", series="Local fixtures", year=2026,
                    publisher="Test lab", isbn="9780000000002", source_url="https://example.test/rev.pdf")


@pytest.fixture
def archive(source_database, service_factory, s3, create_bucket):
    principal, importer = service_factory(Service.SOURCE)
    reviewer, reader = service_factory(Service.READER)
    store = S3OriginalStore(s3, create_bucket(versioned=True))
    with psycopg.connect(source_database, autocommit=True) as db:
        register(db, (CITATION,))

        def add(edition, raw, scope="Site A", *, doc="procedure", grant=True, **extra):
            revision = approve_pdf(
                db, principal_id=principal, citation_id=CITATION.id,
                document=SourceDocument(key=doc), edition_key=str(edition),
                original=OriginalContent.from_bytes(raw), applicability=scope,
                rights=SourceRights(collection=Permission.ALLOWED, basis="Self-authored fixture",
                                    ai_processing=Permission.PROHIBITED),
                **{"regulatory_status": "Test draft", "language": "en", **extra},
            )
            result = import_pdf(importer, store, revision.id, lambda: BytesIO(raw))
            if grant:
                SourceRepository(db).grant_original_read(revision_id=revision.id, principal_id=reviewer)
            return result

        yield db, reader, store, add, reviewer


def decision(a, b):
    return Supersession(request_id=uuid4(), previous=a.revision.id, replacement=b.revision.id,
                        reason="Reviewed replacement of test procedure")


def test_only_changed_paragraphs_reach_the_grammar_and_historical_search(archive, monkeypatch):
    db, reader, store, add, _ = archive
    a, b, c, d = (add(i, *entry) for i, entry in enumerate(EDITIONS))
    assert any(line.kind == "changed" for line in compare_lines(a, b))
    calls = []
    parser = revisions._parse_clause

    def trace(text):
        calls.append(text)
        return parser(text)

    monkeypatch.setattr(revisions, "_parse_clause", trace)
    assert revision_history(reader, a.revision.id).state == "unlinked"
    preview = compare_pdf(reader, store, a.revision.id, b.revision.id)
    assert [x.kind for x in preview.changes] == ["unchanged", "unchanged", "reflowed", "moved"]
    assert not preview.review and not preview.proposals
    assert revision_history(reader, a.revision.id).state == "unlinked"
    one = supersede_pdf(db, reader, store, decision(a, b))
    assert one.delta == preview and not calls
    two = supersede_pdf(db, reader, store, decision(b, c))
    assert calls == ["The reviewer should sign the report.", "The reviewer shall sign the report."]
    assert two.delta.changes[1].changed_fields == ("modality", "modal_text")
    assert [x.number for x in two.delta.changes if not x.retained] == ["1.2"]
    proposal, = two.delta.proposals
    assert proposal.proposition.modality is Modality.RECOMMENDATION
    assert proposal.validation.status is ValidationStatus.PROPOSED
    assert proposal.applicability == "Site A" and proposal.origin is Origin.RULE_EXTRACTED
    assert c.locate(proposal.evidence[0].statement_id).paragraph == "1.2"
    assert c.revision.original == d.revision.original and c.revision.id != d.revision.id
    three = supersede_pdf(db, reader, store, decision(c, d))
    assert three.delta.context_fields == ("applicability",)
    assert all(x.kind == "context" for x in three.delta.changes)
    assert len(calls) == 6 and len(three.delta.proposals) == 4
    assert all(p.applicability == "Site B" for p in three.delta.proposals)
    assert not search_pdf(reader, store, b.revision.id, "shall sign").passages
    historical = search_pdf(reader, store, b.revision.id, "shall sign", include_superseded=True)
    assert historical.history.state == "superseded" and historical.history.applicability == "Site A"
    assert historical.history.recorded_from <= historical.history.superseded_at
    assert historical.history.superseded_at == revision_history(reader, c.revision.id).recorded_from
    assert historical.passages[0].matched_lines[0].fragment.revision_id == b.revision.id
    current = search_pdf(reader, store, d.revision.id, "should sign")
    assert current.history.state == "latest_recorded" and current.history.applicability == "Site B"
    assert len(current.passages) == 1
    assert not search_pdf(reader, store, d.revision.id, "shall sign").passages
    assert read_pdf(reader, store, a.revision.id) == a
    for table in ("model_execution", "knowledge_atom", "verification_job"):
        assert db.execute(f"SELECT count(*) FROM esku.{table}").fetchone() == (0,)


def build_graph(db, a):
    repo = KnowledgeRepository(db)
    concept = Concept(key="test:log", name="Logging")
    repo.register_concept(concept)
    anchors = {x.paragraph: x.statement.id for x in a.anchors()}

    def atom(key, paragraph, version=1, role=EvidenceRole.SUPPORTS):
        candidate = KnowledgeAtom(
            key=key, origin=Origin.ORIGINAL_SOURCE, concept_ids=(concept.id,),
            proposition=Proposition(subject="Form", predicate="has a record", modality=Modality.DESCRIPTION),
            evidence=(Evidence(statement_id=anchors[paragraph], role=role),),
        )
        repo.save_atom(candidate, AtomChange(id=uuid4(), expected_version=version - 1,
                                             actor_id=uuid4(), reason="Fixture"))
        return AtomReference(atom_id=candidate.id, version=version)

    relevant = atom("form", "1.2", role=EvidenceRole.COUNTEREVIDENCE)
    unaffected = atom("form", "1.1", version=2)
    derived, indirect, other = (atom(k, "1.1") for k in ("derived", "indirect", "unrelated"))

    def relationship(key, version, endpoint, paragraph):
        row = Relationship(
            key=key, version=version, origin=Origin.ORIGINAL_SOURCE,
            source=ConceptReference(concept_id=concept.id), target=endpoint,
            relationship_type=RelationshipType.SUPPORTS,
            evidence=(Evidence(statement_id=anchors[paragraph]),),
        )
        repo.register_relationship(row)
        return row.id

    linked = relationship("revision", 1, relevant, "1.1")
    unchanged = relationship("revision", 2, unaffected, "1.1")
    direct = relationship("direct", 1, other, "1.2")

    def inference(key, premise, conclusion, links=()):
        item = Inference(key=key, premises=(premise,), conclusion=conclusion, method="Fixture",
                         relationship_ids=links)
        repo.register_inference(item)
        return item.id

    x = inference("via-link", unaffected, derived, (linked,))
    y = inference("via-premise", derived, indirect)
    z = inference("cycle", indirect, derived)
    inference("other", unaffected, other, (unchanged,))
    return {relevant, derived, indirect}, {concept.id}, {linked, direct}, {x, y, z}


def test_dependency_closure_spans_retained_editions_and_preserves_exact_versions(archive):
    db, reader, store, add, _ = archive
    a, b, c = (add(i, *entry) for i, entry in enumerate(EDITIONS[:3]))
    expected = build_graph(db, a)
    layout = supersede_pdf(db, reader, store, decision(a, b))
    assert layout.impact == revisions.Impact(atoms=(), concepts=(), relationships=(), inferences=())
    request = decision(b, c)
    result = supersede_pdf(db, reader, store, request)
    impact = result.impact
    assert (set(impact.atoms), set(impact.concepts), set(impact.relationships),
            set(impact.inferences)) == expected
    assert supersede_pdf(db, reader, store, request) == result
    assert db.execute("SELECT count(*) FROM esku.atom_event").fetchone() == (5,)
    assert db.execute("SELECT count(*) FROM esku.relationship").fetchone() == (3,)


def test_pair_authorization_before_access_and_private_history(archive, service_factory, monkeypatch):
    db, reader, store, add, reviewer = archive
    a, b = add(1, ORIGINAL), add(2, REVISED, grant=False)
    other = add(3, REFLOWED, doc="another")
    solo, restricted = service_factory(Service.READER)
    SourceRepository(db).grant_original_read(revision_id=a.revision.id, principal_id=solo)
    request = decision(a, b)
    with monkeypatch.context() as m:
        m.setattr(store, "get", lambda *_: pytest.fail("Opened an unauthorized pair"))
        with pytest.raises(SourceAccessDenied):
            compare_pdf(reader, store, a.revision.id, b.revision.id)
        with pytest.raises(SourceAccessDenied):
            supersede_pdf(db, reader, store, request)
        with pytest.raises(SourceIntegrityError):
            supersede_pdf(db, reader, store, decision(a, other))
        with pytest.raises(SourceIntegrityError):
            compare_pdf(reader, store, a.revision.id, a.revision.id)
    SourceRepository(db).grant_original_read(revision_id=b.revision.id, principal_id=reviewer)
    supersede_pdf(db, reader, store, request)
    assert revision_history(restricted, a.revision.id).state == "superseded"
    with pytest.raises(SourceAccessDenied):
        revision_history(restricted, b.revision.id)
    with pytest.raises(SourceAccessDenied):
        supersede_pdf(db, restricted, store, request)
    for role in (Service.READER, Service.CATALOGUE, Service.SOURCE, Service.KNOWLEDGE):
        _, account = service_factory(role)
        with account.connect(role) as conn:
            for operation in ("SELECT * FROM", "DELETE FROM", "INSERT INTO"):
                suffix = " DEFAULT VALUES" if operation == "INSERT INTO" else ""
                with pytest.raises(errors.InsufficientPrivilege):
                    conn.execute(operation + " esku.pdf_revision_event" + suffix)
            if role != Service.READER:
                with pytest.raises(errors.InsufficientPrivilege):
                    conn.execute("SELECT * FROM esku.reader_pdf_history(%s)", (a.revision.id,))
    assert withdraw_pdf(db, b.revision.id)
    monkeypatch.setattr(store, "get", lambda *_: pytest.fail("Read a withdrawn file"))
    with pytest.raises(SourceAccessDenied):
        supersede_pdf(db, reader, store, request)
    with pytest.raises(SourceAccessDenied):
        revision_history(reader, b.revision.id)
    with pytest.raises(SourceAccessDenied):
        compare_pdf(reader, store, a.revision.id, b.revision.id)
    assert revision_history(reader, a.revision.id).state == "superseded"


def sheet(*rows):
    return make_document([[Line(str(i), 44, 348 - 34 * i, text) for i, text in enumerate(rows)]])


def test_add_remove_context_quantities_and_ambiguous_numbers(archive):
    _, reader, store, add, _ = archive
    earlier = add(1, sheet("1.1. The desk shall wait 10 min.", "1.2. Staff may retain the form.",
                           "1.3. Staff shall check the file.", "1.4. Staff may sign the form.",
                           "1.4. Staff may check the date."))
    updated = add(2, sheet("1.1. The desk shall wait 10 s.", "1.2. Staff may not retain the form.",
                           "1.4. Staff may sign the form.", "1.5. Staff must check the date.",
                           "1.6. Two separate sentences. Another sentence."))
    result = compare_pdf(reader, store, earlier.revision.id, updated.revision.id)
    assert [x.kind for x in result.changes] == [
        "changed", "changed", "review", "added", "added", "removed", "review", "review",
    ]
    assert "quantities" in result.changes[0].changed_fields
    assert "negated" in result.changes[1].changed_fields
    assert result.changes[5].number == "1.3" and not result.changes[5].after
    assert len(result.review) == 4 and len(result.proposals) == 3
    assert result.proposals[0].proposition.quantities[0].unit == "s"
    assert result.proposals[1].proposition.negated
    assert result.proposals[2].proposition.modal_text == "must"
    assert all(not (c.before and c.after) for c in result.changes if c.number == "1.4")


def test_scope_in_heading_and_document_is_independent_of_identical_text(archive):
    _, reader, store, add, _ = archive

    def section(label):
        return make_document([[
            Line("h", 44, 370, label, 19), Line("p", 44, 313, "1.1. The desk shall keep the form."),
            Line("a", 44, 260, "1.2. The desk may close the file."),
            Line("next", 44, 210, "Records", 19), Line("b", 44, 155, "2.1. Staff should file a copy."),
        ]])

    first = add(1, section("Local offices"))
    second = add(2, section("Regional offices"))
    changed = compare_pdf(reader, store, first.revision.id, second.revision.id)
    assert {c.number for c in changed.changes if c.kind == "context"} == {"1.1", "1.2"}
    assert next(c for c in changed.changes if c.number == "2.1").retained
    assert len(changed.proposals) == 2
    third = add(3, section("Regional offices"), regulatory_status="Revised", authority="Other lab",
                jurisdiction="Region", language="en-GB")
    result = compare_pdf(reader, store, second.revision.id, third.revision.id)
    assert set(result.context_fields) == {"jurisdiction", "authority", "regulatory_status", "language"}
    assert all(c.kind == "context" for c in result.changes)
    # Both editions are English. Headings still need review. Each sentence
    # requires a new proposal with the revised scope and no inherited approval.
    assert len(result.review) == 2 and len(result.proposals) == 3
    assert all(p.validation.status is ValidationStatus.PROPOSED and
               p.regulatory_status == "Revised" for p in result.proposals)
    assert not any(c.retained for c in result.changes)
    with pytest.raises(SourceIntegrityError, match="English edition"):
        add(4, section("Regional offices"), language="fr")


def test_reflow_keeps_multiline_dependencies_until_text_changes(archive):
    db, reader, store, add, _ = archive
    a, b = add(1, ORIGINAL), add(2, REFLOWED)
    changed = add(3, sheet("1.1. The archive shall keep the audit log.",
                           "1.2. The reviewer shall sign the report.",
                           "1.3. The operator shall not keep the signed original.",
                           "1.4. The archive should check the label."))
    old_lines = list(a.anchors())[2:4]
    repo = KnowledgeRepository(db)
    atom = KnowledgeAtom(
        key="original", origin=Origin.ORIGINAL_SOURCE,
        proposition=Proposition(subject="Operator", predicate="keep", modality=Modality.REQUIREMENT),
        evidence=(Evidence(statement_id=old_lines[1].statement.id),),
    )
    repo.save_atom(atom, AtomChange(id=uuid4(), actor_id=uuid4(), expected_version=0, reason="Fixture"))
    assert not supersede_pdf(db, reader, store, decision(a, b)).impact.atoms
    report = supersede_pdf(db, reader, store, decision(b, changed))
    assert report.impact.atoms == (AtomReference(atom_id=atom.id, version=1),)
    assert report.delta.proposals[0].proposition.negated
    assert repo.get_atom(atom.id).atom == atom


def test_cycle_fork_replay_and_rollback(archive, source_database, monkeypatch):
    admin, reader, store, add, _ = archive
    a, b, c = (add(i, *entry) for i, entry in enumerate(EDITIONS[:3]))
    request = decision(a, b)
    admin.execute("ALTER TABLE esku.pdf_revision_event ADD CONSTRAINT fail_insert CHECK (false)")
    with pytest.raises(errors.CheckViolation):
        supersede_pdf(admin, reader, store, request)
    assert revision_history(reader, a.revision.id).state == "unlinked"
    admin.execute("ALTER TABLE esku.pdf_revision_event DROP CONSTRAINT fail_insert")

    def run(_):
        with psycopg.connect(source_database, autocommit=True) as db:
            return supersede_pdf(db, reader, store, request)

    with ThreadPoolExecutor(2) as pool:
        one, two = pool.map(run, range(2))
    assert one == two
    assert admin.execute("SELECT count(*) FROM esku.pdf_revision_event").fetchone() == (1,)
    for invalid in (decision(a, c), decision(b, a), decision(a, b),
                    request.model_copy(update={"reason": "Changed request"})):
        with pytest.raises(SourceIntegrityError):
            supersede_pdf(admin, reader, store, invalid)
    supersede_pdf(admin, reader, store, decision(b, c))
    monkeypatch.setattr(store, "get", lambda *_: pytest.fail("Replayed a committed request"))
    assert supersede_pdf(admin, reader, store, request) == one
    with pytest.raises(SourceIntegrityError):
        supersede_pdf(admin, reader, store, decision(c, a))
    assert admin.execute("SELECT count(*) FROM esku.pdf_revision_event").fetchone() == (2,)


def test_restore_preserves_supersession_and_applicability(archive, source_database, restore_database):
    db, reader, store, add, _ = archive
    first, new = add(1, ORIGINAL), add(2, REVISED, "Site B")
    request = decision(first, new)
    report = supersede_pdf(db, reader, store, request)
    state = revision_history(reader, first.revision.id)
    restored = restore_database(source_database)
    account = ServiceDatabase(SecretStr(make_conninfo(
        reader.dsn.get_secret_value(), dbname=conninfo_to_dict(restored)["dbname"],
    )))
    with psycopg.connect(restored, autocommit=True) as copy:
        try:
            assert revision_history(account, first.revision.id) == state
            assert state.state == "superseded" and state.applicability == "Site A"
            assert revision_history(account, new.revision.id).applicability == "Site B"
            assert supersede_pdf(copy, account, store, request) == report
            result = search_pdf(account, store, first.revision.id, "signed original", include_superseded=True)
            assert result.history == state and len(result.passages[0].lines) == 2
            assert result.passages[0].lines[1] == list(first.anchors())[3]
            SourceRepository(copy).revoke_original_read(
                revision_id=first.revision.id, principal_id=archive[-1],
            )
            with pytest.raises(SourceAccessDenied):
                revision_history(account, first.revision.id)
        finally:
            for name, in copy.execute("SELECT login_name FROM esku.service_identity").fetchall():
                copy.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(name)))


def test_structured_search_returns_headers_notes_and_exact_cells(archive):
    db, reader, store, add, reviewer = archive
    a = add("structure", structured_pdf())
    key = a.revision.id

    def find(phrase, kind):
        return search_pdf(reader, store, key, phrase, kinds=(kind,))

    assert not search_pdf(reader, store, key, "10 days").passages
    assert not find("Team B 20 days", "cell").passages
    hit, = find("10 days", "cell").passages
    assert hit.matched_lines == hit.lines and hit.cell.row == 1
    later, = find("110 days", "cell").passages
    assert (later.cell.row, later.cell.column, later.cell.segment) == (3, 3, 2)
    assert later.caption == hit.caption and later.caption.page == 1
    assert later.column_header.page == 2 and later.column_header.fragment.text == "Period"
    assert later.row_label.fragment.text == "Index"
    assert [s.fragment.text for s in later.sections] == ["Archive controls", "Review", "Retention"]
    assert all(a.locate(s.statement.id) == s for s in
               (*later.sections, later.caption, later.column_header, later.row_label, *later.lines))
    owner, = find("20 days", "cell").passages
    note, = find("working days", "footnote").passages
    assert owner.notes == note.lines and note.target == owner.lines[0]
    assert find("archive label", "figure").passages[0].image == (204, 200, 396, 240)
    assert find("N = A + B", "equation").passages[0].number == "3"
    assert find("Internal guide", "reference").passages[0].number == "1"
    # A pre-upgrade revision has the old order only. A read must remain read-only.
    assert read_order(reader, store, key)[1].profile == "reading-order/1"
    assert db.execute("DELETE FROM esku.pdf_reading WHERE profile='reading-order/2'").rowcount == 1
    assert find("110 days", "cell").passages == (later,)
    assert db.execute("SELECT profile FROM esku.pdf_reading").fetchall() == [("reading-order/1",)]
    SourceRepository(db).revoke_original_read(revision_id=key, principal_id=reviewer)
    with pytest.raises(SourceAccessDenied):
        find("110 days", "cell")


def test_cell_revision_retains_other_rows_and_retrieves_previous_value(archive):
    db, reader, store, add, _ = archive
    a = add("layout-A", structured_pdf())
    b = add("layout-B", structured_pdf(c3="120 days"))
    old, = search_pdf(reader, store, a.revision.id, "110 days", kinds=("cell",)).passages
    new, = search_pdf(reader, store, b.revision.id, "120 days", kinds=("cell",)).passages
    report = supersede_pdf(db, reader, store, decision(a, b))
    assert report.delta.profile == "paragraph-diff/2" and not report.delta.proposals
    changes = [c for c in report.delta.changes if not c.retained]
    assert len(changes) == 2  # Pixel equivalence of the illustration is unverified.
    change, figure = changes
    assert change.kind == "changed" and figure.kind == "context"
    assert change.before == (old.lines[0].statement.id,) and change.after == (new.lines[0].statement.id,)
    assert change.after in report.delta.review
    assert not search_pdf(reader, store, a.revision.id, "110 days", kinds=("cell",)).passages
    saved = search_pdf(reader, store, a.revision.id, "110 days", kinds=("cell",), include_superseded=True)
    assert saved.passages == (old,)
    assert withdraw_pdf(db, a.revision.id)
    with pytest.raises(SourceAccessDenied):
        search_pdf(reader, store, a.revision.id, "110 days", kinds=("cell",), include_superseded=True)
