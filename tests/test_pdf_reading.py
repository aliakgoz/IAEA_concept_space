"""Physical evidence, logical order and literal retrieval on local documents."""

import os
from io import BytesIO
from uuid import UUID, uuid4

import psycopg
import pytest
from psycopg import errors, sql
from psycopg.types.json import Jsonb

from core.knowledge_model.bibliography import Citation
from core.knowledge_model.pdf import PdfLayout, PdfLine, PdfPage, PdfSource, PdfText
from core.knowledge_model.reading import ReadingOrder
from core.knowledge_model.source import (
    OriginalContent, Permission, SourceDocument, SourceIntegrityError, SourceRevision, SourceRights,
)
from core.source_traceability.archive import SourceAccessDenied
from core.source_traceability.reading import build_order
from evaluation.layout_reference import EXPECTED, MARGINS, WITHOUT_BODY, make_document, reference_pages
from infrastructure.object_storage.s3 import S3OriginalStore
from infrastructure.pdf_import import approve_pdf, import_pdf, read_order, read_pdf, withdraw_pdf
from infrastructure.pdf_parser import parse_pdf
from infrastructure.pdf_search import search_pdf
from infrastructure.postgresql.services import Service
from infrastructure.postgresql.source_repository import SourceRepository
from infrastructure.publications import register

RAW = make_document()
CITATION = Citation(
    code="SHEET", title="Archive review", year=2026, isbn="9780000000002",
    series="Test series", publisher="Test lab", source_url="https://example.test/sheet.pdf",
)
DOCUMENT = SourceDocument(key="test:sheet")
RIGHTS = SourceRights(collection=Permission.ALLOWED, basis="Self-authored evaluation sheet")
requires_reader = pytest.mark.skipif(
    not os.environ.get("ESKU_PDF_PYTHON"), reason="Use the isolated PDF environment",
)


def example(text, data=RAW):
    revision = SourceRevision(
        document_id=DOCUMENT.id, edition_key="test", original=OriginalContent.from_bytes(data),
        title=CITATION.title, media_type="application/pdf", rights=RIGHTS,
    )
    return PdfSource(revision, data, PdfLayout(
        revision_id=revision.id, citation_id=CITATION.id, text=text, quality=text.quality(),
    ))


def geometric(*pages):
    # Unit data can exercise edge cases with no native parser or database.
    text = PdfText(
        parser="test", version="1", core_version="1", ocr=False,
        pages=tuple(PdfPage(
            number=n, crop=(0, 0, 600, 440),
            lines=tuple(PdfLine(text=body, box=(x, y, x+110, y+11)) for x, y, body in page),
        ) for n, page in enumerate(pages, 1)),
    )
    return build_order(example(text, text.model_dump_json().encode()))


def assert_reference(source, order):
    page_lines = reference_pages()
    names = {}
    for anchor in source.anchors():
        physical = source.layout.text.pages[anchor.page-1].lines[anchor.line-1]
        candidates = [
            line for line in page_lines[anchor.page-1]
            if abs(line.x - anchor.box[0]) < 0.02 and anchor.box[1] < line.y < anchor.box[3]
        ]
        assert len(candidates) == 1
        expected = candidates[0]
        assert physical.text == " ".join(expected.text.split())
        assert source.resolve(anchor.fragment) == anchor.fragment.text
        names[anchor.statement.id] = expected.key
    assert len(names) == len(set(names.values())) == sum(map(len, page_lines)) == 36
    assert tuple(names[s] for s in order.headers) == tuple(f"top{n}" for n in MARGINS)
    assert tuple(names[s] for s in order.footers) == tuple(f"bottom{n}" for n in MARGINS)
    assert tuple(
        (b.kind, " ".join(names[s] for s in b.statements)) for b in order.blocks
    ) == EXPECTED
    assert order.pages_without_body == WITHOUT_BODY
    assert order.review_count == 11
    heads = [b for b in order.blocks if b.kind == "heading"]
    assert [b.number for b in heads] == ["1", "2", "3"]
    paragraphs = [b for b in order.blocks if b.kind == "paragraph"]
    assert [b.number for b in paragraphs] == ["1.1", "1.2", "1.3", "1.4", "2.1", "2.2", "3.1"]
    assert [b.heading for b in paragraphs] == [heads[0].id]*4 + [heads[1].id]*2 + [heads[2].id]
    assert len({b.id for b in order.blocks}) == len(EXPECTED)


@requires_reader
def test_reference_layout_preserves_every_native_location():
    source = example(parse_pdf(RAW))
    prior = source.layout.model_dump_json()
    saved = tuple(source.anchors())
    order = build_order(source)
    assert_reference(source, order)
    assert source.layout.profile == "native-lines/1" and not source.layout.text.ocr
    assert source.layout.model_dump_json() == prior and tuple(source.anchors()) == saved
    assert ReadingOrder.model_validate_json(order.model_dump_json()) == build_order(source)
    assert source.layout.text.pages[0].lines[2].text.startswith("1.3.")
    assert order.blocks[1].number == "1.1"


@requires_reader
def test_drawing_order_does_not_control_the_paragraph_sequence():
    raw = make_document([tuple(reversed(lines)) for lines in reference_pages()])
    source = example(parse_pdf(raw), raw)
    assert_reference(source, build_order(source))


def test_ambiguous_gutter_and_side_by_side_cells_do_not_merge():
    order = geometric([(40, 305, "1.1. Entry one"), (305, 305, "another entry.")])
    assert [b.issue for b in order.blocks] == ["ambiguous-layout"] * 2
    order = geometric([
        (40, 305, "1.1. First."), (305, 305, "2.1. Second."),
        (40, 275, "1.2. Third."), (305, 275, "2.2. Fourth."),
    ])
    assert order.review_count == 4


def test_no_join_over_unreadable_page_or_unreliable_word():
    order = geometric(
        [(40, 410, "Manual"), (40, 55, "1.1. Keep the")],
        [(40, 410, "Manual")],
        [(40, 410, "Manual"), (40, 380, "signed copy."), (40, 295, "2.1. Damaged \ufffd.")],
    )
    assert order.pages_without_body == (2,)
    assert [b.issue for b in order.blocks] == [
        "incomplete-text", "uncertain-continuation", "replacement-character",
    ]
    assert len(order.headers) == 3


def test_unrelated_text_and_repeated_body_are_never_silently_dropped():
    small = [(40, 400, "1.1. A printed paragraph."), (40, 240, "Repeated sentence.")]
    result = geometric(small, small)
    assert len(result.blocks) == 4 and not result.headers and not result.footers
    assert len({b.id for b in result.blocks}) == 4
    assert result.blocks[0].number == result.blocks[2].number == "1.1"


def test_reject_duplicate_and_unknown_parent():
    order = geometric([(40, 231, "1.2. Hello.")])
    block, = order.blocks
    for changes in (
        {"blocks": (block, block)}, {"headers": block.statements},
        {"blocks": (block.model_copy(update={"heading": uuid4()}),)},
        {"pages_without_body": (2, 1)}, {"profile": "other"},
    ):
        invalid = order.model_copy(update=changes)
        with pytest.raises(ValueError):
            ReadingOrder.model_validate_json(invalid.model_dump_json())


@pytest.fixture
def archive(service_factory, source_database, s3, create_bucket):
    if not os.environ.get("ESKU_PDF_PYTHON"):
        pytest.skip("Set ESKU_PDF_PYTHON")
    importer, writer = service_factory(Service.SOURCE)
    user, reader = service_factory(Service.READER)
    store = S3OriginalStore(s3, create_bucket(versioned=True))
    with psycopg.connect(source_database, autocommit=True) as db:
        register(db, (CITATION,))
        revision = approve_pdf(
            db, citation_id=CITATION.id, principal_id=importer, document=DOCUMENT,
            edition_key="test", language="en", original=OriginalContent.from_bytes(RAW), rights=RIGHTS,
        )
        original = import_pdf(writer, store, revision.id, lambda: BytesIO(RAW))
        SourceRepository(db).grant_original_read(revision_id=revision.id, principal_id=user)
        yield db, writer, reader, store, original


def test_stored_order_matches_legacy_anchors_and_is_idempotent(archive, monkeypatch):
    db, writer, reader, store, original = archive
    key = original.revision.id
    monkeypatch.setattr("infrastructure.pdf_import.parse_pdf",
                        lambda *args: pytest.fail("An existing revision was parsed twice"))
    source, order = read_order(reader, store, key)
    assert source == original == read_pdf(reader, store, key)
    assert_reference(source, order)
    assert import_pdf(writer, store, key, lambda: BytesIO(RAW)) == source
    stored, = db.execute(
        "SELECT record::text FROM esku.pdf_reading WHERE profile='reading-order/1'"
    ).fetchone()
    assert ReadingOrder.model_validate_json(stored) == order
    assert "custodian" not in stored and "original signature" not in stored
    for table in ("pdf_reading", "pdf_layout", "outbox_event"):
        count = 2 if table == "pdf_reading" else 1
        assert db.execute(f"SELECT count(*) FROM esku.{table}").fetchone() == (count,)
    # Reproduce a pre-upgrade revision with no derived row in this disposable database.
    db.execute("DELETE FROM esku.pdf_reading")
    assert read_order(reader, store, key) == (source, order)
    assert db.execute("SELECT count(*) FROM esku.pdf_reading").fetchone() == (0,)
    assert import_pdf(writer, store, key, lambda: BytesIO(RAW)) == source
    assert db.execute("SELECT count(*) FROM esku.pdf_reading").fetchone() == (2,)
    assert db.execute("SELECT count(*) FROM esku.outbox_event").fetchone() == (1,)


def test_exact_search_returns_source_lines_across_page_break(archive):
    db, _, reader, store, original = archive
    key = original.revision.id
    result = search_pdf(reader, store, key, "KEEP   the original signature", number="1.4")
    assert result.revision_id == key and result.citation_id == CITATION.id
    assert result.profile == "reading-order/2" and not result.more
    assert result.excluded_blocks == 11 and result.pages_without_body == (3,)
    hit, = result.passages
    assert hit.heading.fragment.text == "Record control" and hit.number == "1.4"
    assert [(s.page, s.line) for s in hit.matched_lines] == [(1, 11), (2, 2)]
    assert hit.matched_lines == hit.lines
    for a in hit.lines:
        assert SourceRepository(db).get_statement(a.statement.id) == a.statement
        assert original.locate(a.statement.id) == a
    hit, = search_pdf(reader, store, key, "signature").passages
    assert len(hit.lines) == 2 and hit.matched_lines == (hit.lines[1],)
    hit, = search_pdf(reader, store, key, "not remove the label").passages
    assert hit.number == "2.1" and hit.heading.fragment.text == "Transfer checks"
    assert "unless a supervisor" in hit.lines[1].fragment.text
    hit, = search_pdf(reader, store, key, "signed form").passages
    assert [a.line for a in hit.matched_lines] == [5, 4]
    assert search_pdf(reader, store, key, "the", limit=1).more
    assert search_pdf(reader, store, key, "Check the date").passages
    for term in ("form for review. Reviewers", "copy both", "from the recovered", "reissued",
                 "Page 2", "test copy", "Entry A", "Transfer checks", ".*", "Archive notes"):
        assert not search_pdf(reader, store, key, term).passages
    assert not search_pdf(reader, store, key, "signature", number="1.1").passages
    for table in ("model_execution", "verification_job", "knowledge_atom"):
        assert db.execute(f"SELECT count(*) FROM esku.{table}").fetchone() == (0,)


def test_search_rechecks_grants_before_object_access(archive, service_factory, monkeypatch):
    db, writer, reader, store, original = archive
    _, denied = service_factory(Service.READER)
    _, other = service_factory(Service.SOURCE)
    key = original.revision.id
    assert search_pdf(reader, store, key, "the label").passages
    with other.connect(Service.SOURCE) as conn, pytest.raises(errors.InsufficientPrivilege):
        conn.execute("SELECT esku.save_pdf_reading(%s, '{}'::jsonb)", (key,))
    for account, role in ((reader, Service.READER), (writer, Service.SOURCE)):
        with account.connect(role) as conn:
            for op in ("SELECT * FROM esku.pdf_reading", "DELETE FROM esku.pdf_reading",
                       "INSERT INTO esku.pdf_reading DEFAULT VALUES"):
                with pytest.raises(errors.InsufficientPrivilege):
                    conn.execute(op)
    monkeypatch.setattr(store, "get", lambda *_: pytest.fail("Unauthorized object access"))
    for account in (denied, writer):
        with pytest.raises(SourceAccessDenied):
            search_pdf(account, store, key, "the label")
    assert withdraw_pdf(db, key)
    with pytest.raises(SourceAccessDenied):
        search_pdf(reader, store, key, "the label")


@pytest.mark.parametrize("profile", ["reading-order/1", "reading-order/2"])
def test_reader_rejects_reordered_or_corrupted_source_links(archive, profile):
    db, writer, reader, store, original = archive
    key = original.revision.id
    record, = db.execute("SELECT record FROM esku.pdf_reading WHERE profile=%s", (profile,)).fetchone()
    record["blocks"][1]["statements"].reverse()
    with writer.connect(Service.SOURCE) as conn, pytest.raises(errors.CheckViolation):
        conn.execute("SELECT esku.save_pdf_reading(%s, %s)", (key, Jsonb(record)))
    db.execute("UPDATE esku.pdf_reading SET record=%s WHERE profile=%s", (Jsonb(record), profile))
    with pytest.raises(SourceIntegrityError, match="does not match"):
        search_pdf(reader, store, key, "signed form", profile=profile)
    record["blocks"][1]["statements"] = ["bad"]
    db.execute("UPDATE esku.pdf_reading SET record=%s WHERE profile=%s", (Jsonb(record), profile))
    with pytest.raises(SourceIntegrityError, match="Invalid"):
        read_order(reader, store, key, profile=profile)


@pytest.mark.parametrize("phrase,limit", [("", 10), (" " * 9, 1), ("ab" * 129, 10), ("x", 101)])
def test_bounds_apply_before_search(phrase, limit):
    with pytest.raises(ValueError):
        search_pdf(None, None, UUID(int=0), phrase, limit=limit)


def test_migration_grants_only_the_matching_function(create_database, source_migrations):
    with psycopg.connect(create_database(), autocommit=True) as db:
        for migration in source_migrations[:12]:
            db.execute(migration)
        roles = []
        try:
            for service in ("source", "reader", "catalogue"):
                name = "esku_upgrade_" + uuid4().hex
                db.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(name)))
                roles.append(name)
                db.execute("INSERT INTO esku.service_identity VALUES (%s, %s, %s)",
                           (name, uuid4(), service))
            for migration in source_migrations[12:]:
                db.execute(migration)
            for i, name in enumerate(roles):
                result = db.execute(
                    """SELECT has_function_privilege(%s, 'esku.save_pdf_reading(uuid,jsonb)', 'EXECUTE'),
                              has_function_privilege(%s, 'esku.reader_pdf_order(uuid,text)', 'EXECUTE'),
                              has_function_privilege(%s, 'esku.pdf_readiness(uuid[])', 'EXECUTE'),
                              has_function_privilege(%s, 'esku.reader_pdf_history(uuid)', 'EXECUTE'),
                              has_table_privilege(%s, 'esku.pdf_reading', 'SELECT,INSERT,UPDATE,DELETE'),
                              has_function_privilege(%s, 'esku.source_markup(uuid)', 'EXECUTE'),
                              has_function_privilege(%s, 'esku.reader_markup(uuid)', 'EXECUTE'),
                              has_table_privilege(%s, 'esku.markup_layout', 'INSERT'),
                              has_table_privilege(%s, 'esku.markup_permit', 'SELECT,INSERT,UPDATE,DELETE')""",
                    (name,) * 9,
                ).fetchone()
                assert result == (i == 0, i == 1, i == 0, i == 1, False, i == 0, i == 1, i == 0, False)
                assert db.execute(
                    """SELECT has_table_privilege(%s, 'esku.review_checkpoint', 'SELECT'),
                              has_column_privilege(%s, 'esku.review_checkpoint', 'ticket', 'INSERT'),
                              has_table_privilege(%s, 'esku.review_checkpoint', 'UPDATE,DELETE')""",
                    (name,) * 3,
                ).fetchone() == (i == 1, i == 1, False)
        finally:
            for name in roles:
                db.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(name)))
                db.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(name)))
