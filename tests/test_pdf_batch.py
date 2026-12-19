"""Run mixed batches with self-authored files. Use the pilot for citation checks only."""

import json
import os
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from itertools import repeat
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg import errors, sql

from core.knowledge_model.bibliography import Citation
from core.knowledge_model.source import (
    OriginalContent, Permission, SourceDocument, SourceIntegrityError, SourceRights,
)
from core.source_traceability.archive import SourceAccessDenied
from evaluation.layout_reference import Line, make_document
from infrastructure.object_storage.s3 import S3OriginalStore
from infrastructure.pdf_batch import (
    MAX_ITEMS, NOTICE, BatchItem, Priorities, Status, import_batch, pilot_report, readiness,
)
from infrastructure.pdf_import import approve_pdf, withdraw_pdf
from infrastructure.pdf_parser import PdfLimits
from infrastructure.postgresql.services import Service
from infrastructure.postgresql.source_repository import SourceRepository
from infrastructure.publications import pilot, register

needs_parser = pytest.mark.skipif(
    not os.environ.get("ESKU_PDF_PYTHON"), reason="Set ESKU_PDF_PYTHON for the PDF integration",
)


def citation(n, publisher="Local archive"):
    base = f"978{n:09}"
    check = -sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(base)) % 10
    return Citation(
        code=f"FIX-{n}", isbn=base + str(check), publisher=publisher, year=2026,
        series="Test series", title=f"Archive fixture {n}", source_url=f"https://example.test/{n}.pdf",
    )


def document(n):
    return make_document([(Line("l", 44, 313, f"1.1. The archive shall retain form {n}."),)])


def approve(db, principal, row, raw):
    return approve_pdf(
        db, citation_id=row.id, principal_id=principal, document=SourceDocument(key=row.code),
        edition_key="local", language="en", original=OriginalContent.from_bytes(raw), authority=row.publisher,
        jurisdiction="Test", applicability="Only this fixture", regulatory_status="Draft",
        rights=SourceRights(collection=Permission.ALLOWED, ai_processing=Permission.PROHIBITED,
                            basis="Written here for the batch tests"),
    )


def never():
    pytest.fail("Opened a withheld, duplicate or completed file")


@pytest.fixture
def admin(source_database):
    with psycopg.connect(source_database, autocommit=True) as db:
        yield db


@pytest.fixture
def store(s3, create_bucket):
    return S3OriginalStore(s3, create_bucket(versioned=True))


def test_issuer_policy_is_external_explicit_and_unambiguous(tmp_path):
    policy = Priorities.load()
    assert [policy.rank(name) for name in (
        "IAEA", "international atomic energy agency", "oecd-nea", "EU", "Euratom", "NRC",
        "ICRP", "UNSCEAR", "WENRA", "ENSREG", "IAEA local", "Other",
    )] == [1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4]
    path = tmp_path / "policy.json"
    for data in ([], [[]], ["X"], [["X", 2]], [["  "]], [["X"], [" x "]], [["x", "X"]]):
        path.write_text(json.dumps(data))
        with pytest.raises(ValueError):
            Priorities.load(path)
    assert NOTICE in (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")


def test_bounded_manifest_validates_all_inputs_before_open():
    item = BatchItem(uuid4(), uuid4(), never)
    for items in ([], repeat(item), [item, object()], [item, BatchItem(uuid4(), None, never)]):
        with pytest.raises(ValueError):
            import_batch(None, None, items)
    with pytest.raises(ValueError):
        readiness(None, repeat(uuid4(), MAX_ITEMS + 1))


def test_pilot_is_private_complete_and_does_not_create_permissions(admin, service_factory):
    _, importer = service_factory(Service.SOURCE)
    rows = pilot()
    register(admin, rows[:-1])
    with pytest.raises(SourceIntegrityError, match="complete pilot"):
        pilot_report(importer)
    register(admin, rows[-1:])
    report = pilot_report(importer)
    assert report["edition_count"] == 18 and report["counts"] == {"no_active_permit": 18}
    assert report["notice"] == NOTICE
    assert [e["code"] for e in report["editions"]] == [
        "SF-1", "GSR Part 1 (Rev. 1)", "GSR Part 2", "GSR Part 3", "GSR Part 4 (Rev. 1)",
        "GSR Part 5", "GSR Part 6", "GSR Part 7", "SSR-2/1 (Rev. 1)", "SSR-5", "GSG-3",
        "SSG-23", "SSG-40", "SSG-68", "NSS No. 20", "NSS No. 13", "NSS No. 7", "IAEA-TECDOC-1814",
    ]
    assert all(e["priority"] == 1 and e["files"] == [] for e in report["editions"])
    attempts = import_batch(importer, None, [BatchItem(c.id, uuid4(), never) for c in rows])
    assert len(attempts) == 18 and all(a.status is Status.WITHHELD for a in attempts)
    for table in ("pdf_permit", "source_revision", "pdf_layout", "outbox_event", "knowledge_atom"):
        assert admin.execute(f"SELECT count(*) FROM esku.{table}").fetchone() == (0,)
    for service in (Service.READER, Service.CATALOGUE, Service.KNOWLEDGE):
        _, db = service_factory(service)
        with pytest.raises(SourceAccessDenied):
            pilot_report(db)
        with db.connect(service) as conn, pytest.raises(errors.InsufficientPrivilege):
            conn.execute("SELECT * FROM esku.pdf_readiness(%s::uuid[])", ([rows[0].id],))


def test_exact_file_scope_and_recheck_after_preflight(admin, service_factory, monkeypatch):
    principal, importer = service_factory(Service.SOURCE)
    other_id, other = service_factory(Service.SOURCE)
    first, second = citation(1), citation(2)
    register(admin, (first, second))
    a, b = (approve(admin, principal, first, document(i)) for i in (1, 2))
    outside = approve(admin, other_id, first, document(3))
    row, empty = readiness(importer, [second.id, first.id, first.id, uuid4()])
    assert row.state == "ready" and empty.state == "no_active_permit"
    assert {file.revision_id for file in row.files} == {a.id, b.id}
    for file in row.files:
        assert (file.collection, file.ai_processing, file.redistribution, file.imported) == (
            Permission.ALLOWED, Permission.PROHIBITED, Permission.UNKNOWN, False,
        )
    assert [f.revision_id for f in readiness(other, [first.id])[0].files] == [outside.id]
    with importer.connect(Service.SOURCE) as db:
        assert db.execute("SELECT count(*) FROM esku.pdf_readiness(%s::uuid[])",
                          ([first.id] * (MAX_ITEMS + 1),)).fetchone() == (0,)
        with pytest.raises(errors.InsufficientPrivilege):
            db.execute("SELECT * FROM esku.pdf_permit")
    assert withdraw_pdf(admin, a.id)
    assert import_batch(importer, None, [BatchItem(first.id, b.id, never)],
                        limits=PdfLimits(size=1))[0].status is Status.INVALID

    def revoke_between_steps(*args):
        snapshot = readiness(*args)
        assert snapshot[0].files[0].revision_id == b.id
        assert withdraw_pdf(admin, b.id)
        return snapshot

    monkeypatch.setattr("infrastructure.pdf_batch.readiness", revoke_between_steps)
    result = import_batch(importer, None, [
        BatchItem(first.id, revision_id, never) for revision_id in (a.id, b.id, outside.id, uuid4())
    ] + [BatchItem(second.id, b.id, never), BatchItem(uuid4(), b.id, never)])
    assert len(result) == 6 and all(item.status is Status.WITHHELD for item in result)
    assert readiness(importer, [first.id])[0].state == "no_active_permit"


@needs_parser
def test_mixed_priority_batch_and_targeted_retry(admin, service_factory, store, tmp_path):
    principal, importer = service_factory(Service.SOURCE)
    rows = tuple(citation(i, "Priority lab" if i in (4, 5) else "Local archive") for i in range(6))
    register(admin, rows)
    path = tmp_path / "order.json"
    path.write_text(json.dumps([["PRIORITY   LAB"], ["Local archive"]]))
    policy = Priorities.load(path)
    data = [document(0), document(1), document(2)[:-8], document(3), document(4)]
    revisions = [approve(admin, principal, rows[i], data[i]) for i in range(5)]
    opened = []

    def open_file(i):
        opened.append(i)
        if i == 1:
            raise FileNotFoundError("private path")
        return BytesIO(document(8) if i == 3 else data[i])

    batch = [BatchItem(rows[i].id, r.id, lambda i=i: open_file(i)) for i, r in enumerate(revisions)]
    batch += [BatchItem(rows[5].id, uuid4(), never), BatchItem(rows[4].id, revisions[4].id, never)]
    result = import_batch(importer, store, batch, priorities=policy)
    assert [(a.position, a.status) for a in result] == [
        (4, Status.IMPORTED), (6, Status.DUPLICATE), (5, Status.WITHHELD),
        (0, Status.IMPORTED), (1, Status.UNAVAILABLE), (2, Status.INVALID), (3, Status.INVALID),
    ]
    assert "private path" not in repr(result) and opened == [4, 0, 1, 2, 3]
    assert [e.state for e in readiness(importer, (r.id for r in rows))] == [
        "imported", "ready", "ready", "ready", "imported", "no_active_permit",
    ]
    retry = import_batch(importer, store, [
        BatchItem(rows[i].id, revisions[i].id, lambda i=i: BytesIO(data[i])) for i in (1, 3)
    ])
    assert [out.status for out in retry] == [Status.IMPORTED, Status.IMPORTED]
    assert admin.execute("SELECT count(*) FROM esku.pdf_layout").fetchone() == (4,)
    saved = SourceRepository(admin).get_revision(revisions[4].id)
    assert saved.publisher == saved.authority == "Priority lab" and saved.jurisdiction == "Test"
    assert saved.applicability == "Only this fixture" and saved.regulatory_status == "Draft"
    assert saved.rights == revisions[4].rights and saved.source_url == rows[4].source_url


@needs_parser
def test_per_file_rollback_and_resume_without_duplicate_objects(admin, service_factory, s3, create_bucket):
    principal, importer = service_factory(Service.SOURCE)
    bucket = create_bucket(versioned=True)
    store = S3OriginalStore(s3, bucket)
    rows = tuple(citation(i) for i in range(3))
    register(admin, rows)
    revs = [approve(admin, principal, row, document(i)) for i, row in enumerate(rows)]
    opened = Counter()

    def stream(i):
        opened[i] += 1
        return BytesIO(document(i))

    batch = [BatchItem(row.id, revs[i].id, lambda i=i: stream(i)) for i, row in enumerate(rows)]
    admin.execute(sql.SQL("ALTER TABLE esku.outbox_event ADD CONSTRAINT fail_one CHECK (revision_id <> {})")
                  .format(sql.Literal(revs[1].id)))
    results = import_batch(importer, store, batch)
    assert [r.status for r in results] == [Status.IMPORTED, Status.DATABASE_ERROR, Status.IMPORTED]
    for table in ("pdf_layout", "pdf_reading", "outbox_event", "source_section",
                  "source_statement", "source_revision", "source_document"):
        count = 4 if table == "pdf_reading" else 2
        assert admin.execute(f"SELECT count(*) FROM esku.{table}").fetchone() == (count,), table
    # Each surviving page has its full span and a line without the printed paragraph number.
    fragments = admin.execute(
        "SELECT revision_id, count(*) FROM esku.plain_text_fragment GROUP BY revision_id"
    ).fetchall()
    assert dict(fragments) == {revs[0].id: 2, revs[2].id: 2}
    assert SourceRepository(admin).get_revision(revs[1].id) is None
    admin.execute("ALTER TABLE esku.outbox_event DROP CONSTRAINT fail_one")
    retried = import_batch(importer, store, batch)
    assert [r.status for r in retried] == [Status.ALREADY_IMPORTED, Status.IMPORTED, Status.ALREADY_IMPORTED]
    assert opened == {0: 1, 1: 2, 2: 1}
    assert len(s3.list_object_versions(Bucket=bucket)["Versions"]) == 3
    for table in ("pdf_layout", "pdf_reading", "outbox_event", "source_revision"):
        count = 6 if table == "pdf_reading" else 3
        assert admin.execute(f"SELECT count(*) FROM esku.{table}").fetchone() == (count,)


@needs_parser
def test_interruption_and_concurrent_restarts_use_the_last_commit(admin, service_factory, store):
    principal, importer = service_factory(Service.SOURCE)
    first = citation(1)
    register(admin, (first,))
    a, b = (approve(admin, principal, first, document(i)) for i in (1, 2))
    opened = []

    class StopRun(BaseException):
        pass

    def second():
        opened.append(2)
        if opened.count(2) == 1:
            raise StopRun()
        return BytesIO(document(2))

    def initial():
        opened.append(1)
        return BytesIO(document(1))

    batch = (BatchItem(first.id, a.id, initial), BatchItem(first.id, b.id, second))
    with pytest.raises(StopRun):
        import_batch(importer, store, batch)
    half, = readiness(importer, [first.id])
    assert half.state == "ready" and {f.revision_id for f in half.files if f.imported} == {a.id}
    with ThreadPoolExecutor(2) as pool:
        runs = list(pool.map(lambda _: import_batch(importer, store, batch), range(2)))
    assert all(run[0].status is Status.ALREADY_IMPORTED for run in runs)
    assert {run[1].status for run in runs} == {Status.IMPORTED, Status.ALREADY_IMPORTED}
    assert opened == [1, 2, 2] and readiness(importer, [first.id])[0].state == "imported"
    assert admin.execute("SELECT count(*) FROM esku.outbox_event").fetchone() == (2,)
    assert withdraw_pdf(admin, a.id)
    assert import_batch(importer, store, [BatchItem(first.id, a.id, never)])[0].status is Status.WITHHELD
