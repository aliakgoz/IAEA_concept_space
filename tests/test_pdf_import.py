"""A self-authored PDF fixture. This suite never fetches a publication."""

import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from uuid import uuid4

import psycopg
import pytest
from psycopg import errors, sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from pydantic import SecretStr

from core.knowledge_model.bibliography import Citation
from core.knowledge_model.knowledge import AtomChange
from core.knowledge_model.pdf import PdfLayout, PdfSource, compare_lines
from core.knowledge_model.source import (
    OriginalContent, Permission, SourceDocument, SourceIntegrityError, SourceRights,
)
from core.source_traceability.archive import SourceAccessDenied
from core.source_traceability.extraction import LocalSelection, extract_atom
from infrastructure.object_storage.s3 import S3OriginalStore
from infrastructure.pdf_import import approve_pdf, import_pdf, read_order, read_pdf, withdraw_pdf
from infrastructure.pdf_parser import PdfLimits, parse_pdf
from infrastructure.postgresql.knowledge_repository import KnowledgeRepository
from infrastructure.postgresql.records import insert_record
from infrastructure.postgresql.services import Service, ServiceDatabase, read_original
from infrastructure.postgresql.source_repository import SourceRepository
from infrastructure.publications import register

pytestmark = pytest.mark.skipif(
    not os.environ.get("ESKU_PDF_PYTHON"), reason="Set ESKU_PDF_PYTHON to run the PDF integration",
)

CITATION = Citation(
    code="TEST-1", title="Archive procedure", series="Local fixtures", publisher="Test laboratory",
    year=2026, isbn="9780000000002", source_url="https://example.test/archive.pdf",
)
DOCUMENT = SourceDocument(key="fixture:archive")
RIGHTS = SourceRights(collection=Permission.ALLOWED, basis="Self-authored local test document")
FIRST = "The archive shall retain the signed form."
SECOND = "The archive should not copy the draft."


def make_pdf(*pages, rotation=0, crop=b''):
    """Create uncompressed text in physical page order. Origin is bottom left."""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count %d /Kids [" % len(pages)
        + b" ".join(b"%d 0 R" % (4 + 2 * i) for i in range(len(pages))) + b"] >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for i, lines in enumerate(pages):
        stream = b"".join(
            b"BT /F1 12 Tf 72 %d Td (%s) Tj ET\n" % (740 - 30 * j, text.encode("ascii"))
            for j, text in enumerate(lines)
        )
        objects.extend((
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Rotate %d " % rotation + crop
            + b"/Resources << /Font << /F1 3 0 R >> >> /Contents %d 0 R >>" % (5 + 2 * i),
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"endstream",
        ))
    data = b"%PDF-1.4\n"
    references = []
    for i, obj in enumerate(objects, 1):
        references.append(b"%010d 00000 n \n" % len(data))
        data += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    size = len(objects) + 1
    return (data + b"xref\n0 %d\n0000000000 65535 f \n" % size + b"".join(references)
            + b"trailer\n<< /Root 1 0 R /Size %d >>\nstartxref\n%d\n%%%%EOF\n" % (size, len(data)))


RAW = make_pdf(["Archive", "1.1. " + FIRST], ["Archive", "2.3. " + SECOND])


@pytest.fixture
def admin(source_database):
    with psycopg.connect(source_database, autocommit=True) as db:
        register(db, (CITATION,))
        yield db


def permit(admin, principal, raw=RAW, **options):
    return approve_pdf(admin, **{
        "principal_id": principal, "citation_id": CITATION.id, "document": DOCUMENT,
        "edition_key": "2026", "original": OriginalContent.from_bytes(raw), "rights": RIGHTS,
        "authority": "Test laboratory", "jurisdiction": "Test", "language": "en",
        "applicability": "Fixture only", "regulatory_status": "Test draft", **options,
    })


@pytest.fixture
def store(s3, create_bucket):
    return S3OriginalStore(s3, create_bucket(versioned=True))


def test_pdf_anchor_round_trip_with_rule_evidence(admin, service_factory, store):
    principal, importer = service_factory(Service.SOURCE)
    reader_id, reader = service_factory(Service.READER)
    revision = permit(admin, principal)
    assert revision == permit(admin, principal)
    imported = import_pdf(importer, store, revision.id, lambda: BytesIO(RAW))
    with pytest.raises(SourceAccessDenied):
        read_pdf(reader, store, revision.id)
    repo = SourceRepository(admin)
    repo.grant_original_read(revision_id=revision.id, principal_id=reader_id)
    assert read_original(reader, store, revision.id) == RAW
    source = read_pdf(reader, store, revision.id)
    assert source == imported
    assert source.layout.citation_id == CITATION.id
    info = source.layout.text
    assert (info.parser, info.version, info.core_version, info.ocr) == (
        "docling-parse", "7.29.1", "2.110.0", False,
    )
    assert source.layout.quality.model_dump() == {
        "text_lines": 4, "pages_without_text": (), "replacement_characters": 0,
    }
    assert info.decoded() == f"Archive\n1.1. {FIRST}\fArchive\n2.3. {SECOND}"
    assert revision.title == CITATION.title and revision.source_url == CITATION.source_url
    assert revision.jurisdiction == "Test" and revision.authority == CITATION.publisher
    header, first, repeated, second = source.anchors()
    assert header.paragraph is None and header.fragment.id != repeated.fragment.id
    assert (second.page, second.line, second.reading_order, second.paragraph) == (2, 2, 3, "2.3")
    assert info.pages[1].crop == (0, 0, 612, 792)
    left, bottom, right, top = second.box
    assert left == pytest.approx(72) and bottom < 710 < top and 200 < right < 400
    actor, knowledge = service_factory(Service.KNOWLEDGE)
    for anchor, expected in [(first, FIRST), (second, SECOND)]:
        assert source.resolve(anchor.fragment) == expected
        assert anchor.fragment.start == info.decoded().index(expected)
        assert repo.get_fragment(anchor.fragment.id) == anchor.fragment
        statement = repo.get_statement(anchor.statement.id)
        assert statement == anchor.statement
        assert repo.get_section(statement.section_id).number == str(anchor.page)
        atom = extract_atom(source, anchor.fragment, statement)
        with knowledge.connect(Service.KNOWLEDGE) as db:
            KnowledgeRepository(db).save_atom(atom, AtomChange(
                id=uuid4(), actor_id=actor, expected_version=0, reason="PDF test evidence",
            ))
        with knowledge.connect(Service.KNOWLEDGE) as db:
            stored = KnowledgeRepository(db).get_atom(atom.id).atom
        assert source.locate(stored.evidence[0].statement_id) == anchor
        assert atom.applicability == "Fixture only" and atom.regulatory_status == "Test draft"
    assert atom.proposition.negated and atom.proposition.modal_text == "should not"
    with pytest.raises(SourceAccessDenied):
        LocalSelection(source, second.fragment).request()
    with pytest.raises(SourceIntegrityError):
        source.resolve(first.fragment.model_copy(update={"text": "X" * len(FIRST)}))
    with pytest.raises(SourceIntegrityError):
        PdfSource(revision, RAW[:-1], source.layout)
    with pytest.raises(ValueError):
        PdfLayout.model_validate_json(source.layout.model_dump_json().replace('"text_lines":4', '"text_lines":5'))


def test_reject_before_open_and_before_storage(admin, service_factory, s3, create_bucket):
    principal, importer = service_factory(Service.SOURCE)
    _, other = service_factory(Service.SOURCE)
    reader_id, reader = service_factory(Service.READER)
    bucket = create_bucket()
    store = S3OriginalStore(s3, bucket)
    for rights in (SourceRights(), SourceRights(collection=Permission.PROHIBITED, basis="Denied"),
                   SourceRights(collection=Permission.ALLOWED)):
        with pytest.raises(SourceAccessDenied):
            permit(admin, principal, rights=rights)
    with pytest.raises(SourceAccessDenied):
        permit(admin, reader_id)
    with pytest.raises(SourceIntegrityError):
        permit(admin, principal, citation_id=uuid4())
    revision = permit(admin, principal)
    with pytest.raises(SourceAccessDenied):
        permit(admin, principal, applicability="Different")
    for account, key in ((other, revision.id), (reader, revision.id), (importer, uuid4())):
        with pytest.raises(SourceAccessDenied):
            import_pdf(account, store, key, lambda: pytest.fail("Opened without permission"))
    with pytest.raises(SourceIntegrityError, match="size"):
        import_pdf(importer, store, revision.id, lambda: pytest.fail("Opened"), PdfLimits(size=64))
    for data in (RAW[:-5], RAW + b"!", RAW.replace(b"shall", b"might")):
        with pytest.raises(SourceIntegrityError, match="fingerprint"):
            import_pdf(importer, store, revision.id, lambda: BytesIO(data))
    bad = RAW[:-10]
    broken = permit(admin, principal, bad)
    with pytest.raises(SourceIntegrityError, match="trailer"):
        import_pdf(importer, store, broken.id, lambda: BytesIO(bad))
    assert s3.list_objects_v2(Bucket=bucket)["KeyCount"] == 0
    assert admin.execute("SELECT count(*) FROM esku.source_revision").fetchone() == (0,)
    for account, service in ((importer, Service.SOURCE), (reader, Service.READER)):
        with account.connect(service) as db:
            for command in ("SELECT * FROM esku.pdf_permit", "UPDATE esku.pdf_permit SET revoked_at = NULL",
                            "SELECT * FROM esku.pdf_layout", "DELETE FROM esku.pdf_layout"):
                with pytest.raises(errors.InsufficientPrivilege):
                    db.execute(command)
    with importer.connect(Service.SOURCE) as db, pytest.raises(errors.CheckViolation):
        with db.transaction():
            insert_record(db, "source_document", DOCUMENT)
            insert_record(db, "source_revision", revision)


def test_withdrawal_stops_reads_and_imports(admin, service_factory, store):
    principal, importer = service_factory(Service.SOURCE)
    who, reader = service_factory(Service.READER)
    revision = permit(admin, principal)
    source = import_pdf(importer, store, revision.id, lambda: BytesIO(RAW))
    repo = SourceRepository(admin)
    repo.grant_original_read(revision_id=revision.id, principal_id=who)
    assert read_pdf(reader, store, revision.id) == source
    assert withdraw_pdf(admin, revision.id)
    assert not withdraw_pdf(admin, revision.id)
    for read in (read_pdf, read_original):
        with pytest.raises(SourceAccessDenied):
            read(reader, store, revision.id)
    with pytest.raises(SourceAccessDenied):
        permit(admin, principal)
    with pytest.raises(SourceAccessDenied):
        import_pdf(importer, store, revision.id, lambda: pytest.fail("Opened"))
    assert repo.get_revision(revision.id) == revision


def test_duplicate_imports_are_serialized(admin, service_factory, s3, create_bucket, monkeypatch):
    principal, importer = service_factory(Service.SOURCE)
    revision = permit(admin, principal)
    bucket = create_bucket(versioned=True)
    originals = S3OriginalStore(s3, bucket)
    calls = []

    def parse_once(*args):
        calls.append(True)
        return parse_pdf(*args)

    monkeypatch.setattr("infrastructure.pdf_import.parse_pdf", parse_once)

    def attempt(_):
        return import_pdf(importer, originals, revision.id, lambda: BytesIO(RAW))

    with ThreadPoolExecutor(2) as executor:
        one, two = executor.map(attempt, range(2))
    assert one == two == attempt(3) and len(calls) == 1
    assert len(s3.list_object_versions(Bucket=bucket)["Versions"]) == 1
    for table, expected in (("source_revision", 1), ("outbox_event", 1), ("pdf_layout", 1),
                            ("source_section", 2), ("source_statement", 4), ("plain_text_fragment", 6)):
        assert admin.execute(f"SELECT count(*) FROM esku.{table}").fetchone() == (expected,)


def test_changed_revision_keeps_prior_anchors(admin, service_factory, store):
    principal, importer = service_factory(Service.SOURCE)
    who, reader = service_factory(Service.READER)
    changed = make_pdf(["Archive", "1.1. " + FIRST, "Extra"], ["Archive", "2.3. " + FIRST])
    original, replacement = (permit(admin, principal, data) for data in (RAW, changed))
    assert original.id != replacement.id
    old = import_pdf(importer, store, original.id, lambda: BytesIO(RAW))
    new = import_pdf(importer, store, replacement.id, lambda: BytesIO(changed))
    assert [d.kind for d in compare_lines(old, new)] == [
        "unchanged", "unchanged", "added", "unchanged", "changed",
    ]
    assert [d.kind for d in compare_lines(new, old)].count("removed") == 1
    old_anchor = list(old.anchors())[-1]
    SourceRepository(admin).grant_original_read(revision_id=original.id, principal_id=who)
    prior = read_pdf(reader, store, original.id)
    assert prior.locate(old_anchor.statement.id).fragment.text == SECOND
    with pytest.raises(SourceIntegrityError):
        new.locate(old_anchor.statement.id)
    with pytest.raises(SourceIntegrityError):
        new.resolve(old_anchor.fragment)
    with pytest.raises(SourceAccessDenied):
        read_pdf(reader, store, replacement.id)
    assert admin.execute("SELECT count(*) FROM esku.outbox_event").fetchone() == (2,)


def test_new_edition_has_separate_citation_and_grants(admin, service_factory, store):
    principal, importer = service_factory(Service.SOURCE)
    who, reader = service_factory(Service.READER)
    updated = Citation(**{
        **CITATION.model_dump(), "isbn": "9780000000019", "year": 2027, "code": "TEST-2",
        "source_url": "https://example.test/archive-2.pdf",
    })
    register(admin, (updated,))
    moved = make_pdf(["Archive"], ["1.1. " + FIRST], ["Archive", "2.3. " + SECOND])
    first = permit(admin, principal)
    next_edition = permit(admin, principal, moved, citation_id=updated.id, edition_key="2027")
    earlier = import_pdf(importer, store, first.id, lambda: BytesIO(RAW))
    later = import_pdf(importer, store, next_edition.id, lambda: BytesIO(moved))
    assert earlier.layout.citation_id == CITATION.id and later.layout.citation_id == updated.id
    assert earlier.revision.document_id == later.revision.document_id
    assert earlier.revision.source_url != later.revision.source_url
    assert [c.kind for c in compare_lines(earlier, later)] == ["unchanged", "moved", "moved", "moved"]
    SourceRepository(admin).grant_original_read(revision_id=first.id, principal_id=who)
    assert read_pdf(reader, store, first.id) == earlier
    with pytest.raises(SourceAccessDenied):
        read_pdf(reader, store, next_edition.id)


def test_failed_commit_retry_keeps_one_object(admin, service_factory, s3, create_bucket):
    principal, importer = service_factory(Service.SOURCE)
    data = make_pdf(["Single line"], [], ["End"])
    revision = permit(admin, principal, data)
    bucket = create_bucket(versioned=True)
    originals = S3OriginalStore(s3, bucket)
    admin.execute("ALTER TABLE esku.outbox_event ADD CONSTRAINT interrupt CHECK (false)")
    with pytest.raises(errors.CheckViolation):
        import_pdf(importer, originals, revision.id, lambda: BytesIO(data))
    for table in ("source_revision", "pdf_layout", "pdf_reading", "plain_text_fragment", "source_statement"):
        assert admin.execute(f"SELECT count(*) FROM esku.{table}").fetchone() == (0,)
    admin.execute("ALTER TABLE esku.outbox_event DROP CONSTRAINT interrupt")
    source = import_pdf(importer, originals, revision.id, lambda: BytesIO(data))
    assert source.layout.quality.pages_without_text == (2,)
    assert source.layout.text.decoded() == "Single line\f\fEnd"
    assert list(source.anchors())[-1].page == 3
    assert len(s3.list_object_versions(Bucket=bucket)["Versions"]) == 1


@pytest.mark.parametrize("data,limits,error", [
    (RAW, PdfLimits(pages=1), "page limit"),
    (RAW, PdfLimits(lines=1), "line limit"),
    (RAW, PdfLimits(output=20), "result limit"),
    (make_pdf([]), PdfLimits(), "OCR"),
], ids=["page-count", "line-count", "output-size", "no-native-text"])
def test_unsupported_pdf_and_limits(data, limits, error):
    with pytest.raises(SourceIntegrityError, match=error):
        parse_pdf(data, limits)


def test_nonzero_crop_origin_uses_visible_display_coordinates():
    data = make_pdf(["Offset crop."], crop=b"/CropBox [50 30 600 780] ")
    page, = parse_pdf(data).pages
    assert page.crop == (0, 0, 550, 750)
    line, = page.lines
    assert line.text == "Offset crop."
    left, bottom, right, top = line.box
    assert left == pytest.approx(72 - 50)
    assert bottom < 740 - 30 < top and right <= 550


def test_rotated_page_uses_display_coordinates():
    page, = parse_pdf(make_pdf(["Text"], rotation=90)).pages
    assert page.crop == (0, 0, 792, 612)
    line, = page.lines
    assert line.text == "Text"
    l, b, r, t = line.box
    assert l < 740 < r and t == pytest.approx(612 - 72) and 510 < b < 520


def test_restore_keeps_anchors_and_revocation(
    admin, service_factory, store, source_database, restore_database,
):
    principal, importer = service_factory(Service.SOURCE)
    who, reader = service_factory(Service.READER)
    revision = permit(admin, principal)
    source = import_pdf(importer, store, revision.id, lambda: BytesIO(RAW))
    SourceRepository(admin).grant_original_read(revision_id=revision.id, principal_id=who)
    _, order = read_order(reader, store, revision.id)
    restored = restore_database(source_database)
    recovered = ServiceDatabase(SecretStr(make_conninfo(
        reader.dsn.get_secret_value(), dbname=conninfo_to_dict(restored)["dbname"],
    )))
    with psycopg.connect(restored, autocommit=True) as copy:
        try:
            assert read_pdf(recovered, store, revision.id) == source
            assert read_order(recovered, store, revision.id) == (source, order)
            assert copy.execute("SELECT profile FROM esku.pdf_reading ORDER BY profile").fetchall() == [
                ("reading-order/1",), ("reading-order/2",),
            ]
            anchor = list(source.anchors())[-1]
            assert SourceRepository(copy).get_statement(anchor.statement.id) == anchor.statement
            assert withdraw_pdf(copy, revision.id)
            with pytest.raises(SourceAccessDenied):
                read_pdf(recovered, store, revision.id)
            with pytest.raises(SourceAccessDenied):
                read_order(recovered, store, revision.id)
        finally:
            for account in (importer, reader):
                role = conninfo_to_dict(account.dsn.get_secret_value())["user"]
                copy.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(role)))


def test_invalid_pdf_and_worker_failures(monkeypatch):
    for raw in (b"%PDF-1.7\n", RAW[:-18], b"html", RAW.replace(b"/Catalog", b"/Encrypt"),
                RAW[:RAW.rfind(b"startxref")] + b"startxref\n1\n%%EOF"):
        with pytest.raises(SourceIntegrityError):
            parse_pdf(raw)
    with pytest.raises(ValueError):
        PdfLimits(pages=0)
    with pytest.raises(ValueError):
        PdfLimits(timeout=90)

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("reader", 1)

    monkeypatch.setattr("infrastructure.pdf_parser.subprocess.run", timeout)
    with pytest.raises(SourceIntegrityError, match="timed out"):
        parse_pdf(RAW)
    monkeypatch.setattr("infrastructure.pdf_parser.subprocess.run",
                        lambda *a, **kw: subprocess.CompletedProcess([], 0))
    with pytest.raises(SourceIntegrityError, match="output"):
        parse_pdf(RAW)
