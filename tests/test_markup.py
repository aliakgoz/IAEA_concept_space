from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from uuid import uuid4

import psycopg
import pytest
from psycopg import errors, sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from pydantic import SecretStr

from core.knowledge_model.markup import DOCX
from core.knowledge_model.source import (
    OriginalContent, Permission, SourceDocument, SourceIntegrityError, SourceRevision, SourceRights,
)
from core.source_traceability.archive import SourceAccessDenied
from evaluation.element_reference import FORMATS, HTML, MAIN, TEXT, XML, package
from infrastructure.markup_import import _parse, approve_markup, import_markup, read_markup, withdraw_markup
from infrastructure.object_storage.s3 import S3OriginalStore
from infrastructure.postgresql.services import Service, ServiceDatabase, read_original
from infrastructure.postgresql.source_repository import SourceRepository

DOCUMENT = SourceDocument(key="test:elements")


def edition(media, raw, label="first"):
    return SourceRevision(
        document_id=DOCUMENT.id, edition_key=label, original=OriginalContent.from_bytes(raw),
        title="Archive", media_type=media, language="en",
        rights=SourceRights(collection=Permission.ALLOWED, basis="Local test",
                            ai_processing=Permission.PROHIBITED, redistribution=Permission.PROHIBITED),
    )


@pytest.fixture
def archive(source_database, service_factory, s3, create_bucket):
    principal, importer = service_factory(Service.SOURCE)
    reviewer, reader = service_factory(Service.READER)
    store = S3OriginalStore(s3, create_bucket(versioned=True))
    with psycopg.connect(source_database, autocommit=True) as db:
        yield db, principal, importer, reviewer, reader, store


@pytest.mark.parametrize("media", FORMATS)
def test_element_round_trip_and_withdrawal(archive, media, service_factory, monkeypatch):
    db, principal, importer, reviewer, reader, store = archive
    raw, paths = FORMATS[media]
    revision = edition(media, raw)
    key = approve_markup(db, document=DOCUMENT, principal_id=principal, revision=revision)
    repo = SourceRepository(db)
    _, other = service_factory(Service.SOURCE)

    def forbidden(*args):
        pytest.fail("Access before checking permission")

    with pytest.raises(SourceAccessDenied):
        import_markup(other, store, key, forbidden)
    with pytest.raises(SourceIntegrityError):
        import_markup(importer, store, key, lambda: BytesIO(raw + b"x"))
    with ThreadPoolExecutor(max_workers=2) as workers:
        a, b = workers.map(lambda _: import_markup(importer, store, key, lambda: BytesIO(raw)), (1, 2))
    assert a == b
    with pytest.raises(SourceAccessDenied):
        read_markup(reader, store, key)
    repo.grant_original_read(revision_id=key, principal_id=reviewer)
    assert read_original(reader, store, key) == raw
    doc = read_markup(reader, store, key)
    assert doc == a and not doc.layout.ocr and doc.layout.engine.startswith("python/")
    assert doc.layout.omitted_subtrees == (3 if media == "text/html" else 0)
    assert [b.kind for b in doc.layout.blocks] == ["heading", "heading", "paragraph", "cell"]
    assert tuple(doc.resolve(a.fragment) for a in doc.anchors) == TEXT
    assert tuple(a.element.path for a in doc.anchors) == paths
    assert tuple(a.fragment.start for a in doc.anchors) == (0, 8, 19, 57)
    ids = tuple(s.id for s, _ in doc.sections)
    assert len(ids) == 2 and repo.get_section(ids[1]).parent_id == ids[0]
    assert doc.anchors[-1].ancestors == ids and doc.anchors[1].ancestors == ids[:1]
    assert doc.resolve(doc.sections[1][1]) == "\n".join(TEXT[1:])
    for line in doc.anchors:
        assert doc.locate(line.statement.id) == line
        assert repo.get_statement(line.statement.id) == line.statement
        assert repo.get_fragment(line.fragment.id) == line.fragment
        assert line.part == ("word/document.xml" if media == DOCX else None)
    with pytest.raises(SourceIntegrityError):
        doc.resolve(doc.anchors[0].fragment.model_copy(update={"text": "Other"}))
    with pytest.raises(SourceIntegrityError):
        doc.locate(uuid4())
    for table in ("source_revision", "markup_layout", "outbox_event"):
        assert db.execute(f"SELECT count(*) FROM esku.{table}").fetchone() == (1,)
    monkeypatch.setattr(store, "get", forbidden)
    repo.revoke_original_read(revision_id=key, principal_id=reviewer)
    with pytest.raises(SourceAccessDenied):
        read_markup(reader, store, key)
    repo.grant_original_read(revision_id=key, principal_id=reviewer)
    assert withdraw_markup(db, key) and not withdraw_markup(db, key)
    with pytest.raises(SourceAccessDenied):
        import_markup(importer, store, key, forbidden)
    with pytest.raises(SourceAccessDenied):
        read_markup(reader, store, key)
    with pytest.raises(SourceAccessDenied):
        read_original(reader, store, key)


def test_element_rollback_and_tamper_detection(archive):
    db, principal, writer, reviewer, reader, store = archive
    rev = edition("application/xml", XML)
    with pytest.raises(SourceAccessDenied):
        approve_markup(db, document=DOCUMENT, principal_id=principal,
                       revision=rev.model_copy(update={"rights": SourceRights()}))
    for role, client in ((Service.SOURCE, writer), (Service.READER, reader)):
        with client.connect(role) as conn:
            for table in ("markup_permit", "markup_layout"):
                with pytest.raises(errors.InsufficientPrivilege):
                    conn.execute(f"SELECT * FROM esku.{table}")
    key = approve_markup(db, document=DOCUMENT, principal_id=principal, revision=rev)
    db.execute("ALTER TABLE esku.outbox_event ADD CONSTRAINT fail_one CHECK (false)")
    with pytest.raises(errors.CheckViolation):
        import_markup(writer, store, key, lambda: BytesIO(XML))
    assert not db.execute("SELECT 1 FROM esku.source_revision").fetchone()
    assert not db.execute("SELECT 1 FROM esku.markup_layout").fetchone()
    db.execute("ALTER TABLE esku.outbox_event DROP CONSTRAINT fail_one")
    import_markup(writer, store, key, lambda: BytesIO(XML))
    SourceRepository(db).grant_original_read(revision_id=key, principal_id=reviewer)
    db.execute("""UPDATE esku.markup_layout SET record=jsonb_set(record,
                  '{blocks,2,text}',to_jsonb('Different'::text))""")
    with pytest.raises(SourceIntegrityError, match="no longer match"):
        read_markup(reader, store, key)


@pytest.mark.parametrize("media,raw", [
    ("text/html", b"<p>unclear <script>never</script>"),
    ("text/html", b"<p>invalid text \xff</p>"),
    ("text/html", b"<div>" * 65 + HTML + b"</div>" * 65),
    ("application/xml", b'<!DOCTYPE d [<!ENTITY x "not allowed">]><d><p>&x;</p></d>'),
    ("application/xml", b'<doc><p>bad</doc>'),
    ("application/xml", b"<doc><p>before<p>nested</p></p></doc>"),
    (DOCX, package(**{"../outside": "refuse"})),
    (DOCX, package(**{"word/vbaProject.bin": "refuse"})),
    (DOCX, package(MAIN.replace("<w:body>", "<w:body><w:del/>"))),
    (DOCX, package("x" * (4 * 1024**2 + 1))),
    (DOCX, HTML),
], ids=["unbalanced", "encoding", "depth", "entity", "xml", "nested", "path", "macro",
        "tracked", "expanded-size", "type"])
def test_reject_unsupported_or_unsafe_inputs(media, raw):
    with pytest.raises(SourceIntegrityError):
        _parse(edition(media, raw), raw)


def test_restored_element_evidence_and_separate_permissions(archive, source_database, restore_database):
    db, principal, writer, user, reader, store = archive
    expected = {}
    for media, (raw, _) in FORMATS.items():
        key = approve_markup(db, document=DOCUMENT, principal_id=principal, revision=edition(media, raw))
        expected[key] = import_markup(writer, store, key, lambda: BytesIO(raw))
        SourceRepository(db).grant_original_read(revision_id=key, principal_id=user)
    blocked = edition("text/html", HTML).id
    assert withdraw_markup(db, blocked)
    restored = restore_database(source_database)
    client = ServiceDatabase(SecretStr(make_conninfo(
        reader.dsn.get_secret_value(), dbname=conninfo_to_dict(restored)["dbname"],
    )))
    with psycopg.connect(restored, autocommit=True) as copy:
        try:
            with pytest.raises(SourceAccessDenied):
                read_markup(client, store, blocked)
            for key, prior in expected.items():
                if key != blocked:
                    saved = read_markup(client, store, key)
                    assert saved == prior
                    for a in saved.anchors:
                        assert SourceRepository(copy).get_statement(a.statement.id) == a.statement
        finally:
            for name, in copy.execute("SELECT login_name FROM esku.service_identity").fetchall():
                copy.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(name)))
