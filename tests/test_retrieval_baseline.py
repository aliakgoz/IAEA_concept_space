import json
import os
from io import BytesIO
from pathlib import Path

import psycopg
import pytest

from core.knowledge_model.source import Permission
from core.source_traceability.archive import SourceAccessDenied
from evaluation.retrieval_baseline import measure, query_digest
from evaluation.retrieval_reference import CITATION, DOCUMENT, ORIGINAL, PDF, QUERIES, RIGHTS, VERSION
from infrastructure.object_storage.s3 import S3OriginalStore
from infrastructure.pdf_import import approve_pdf, import_pdf, withdraw_pdf
from infrastructure.pdf_search import _position, search_pdf
from infrastructure.postgresql.services import Service
from infrastructure.postgresql.source_repository import SourceRepository
from infrastructure.publications import register


def test_frozen_queries_and_development_pdf():
    assert query_digest() == "51aada52ae00be1bd7b447d7effa232dd74fde292bfd402b6ebf851e362b30d4"
    assert ORIGINAL.sha256 == "4adb512a43a8a3fdf642cb489014cea2e7c95bec8a242e9f95b86149ae902dd2"
    assert len(QUERIES) == len({q.key for q in QUERIES}) == 24
    assert RIGHTS.ai_processing == Permission.PROHIBITED


@pytest.fixture
def benchmark(source_database, service_factory, s3, create_bucket):
    if not os.environ.get("ESKU_PDF_PYTHON"):
        pytest.skip("Set ESKU_PDF_PYTHON for the retrieval fixture")
    owner, writer = service_factory(Service.SOURCE)
    principal, reader = service_factory(Service.READER)
    store = S3OriginalStore(s3, create_bucket(versioned=True))
    with psycopg.connect(source_database, autocommit=True) as db:
        register(db, (CITATION,))
        revision = approve_pdf(
            db, citation_id=CITATION.id, principal_id=owner, document=DOCUMENT,
            edition_key=VERSION, original=ORIGINAL, rights=RIGHTS, language="en",
            applicability="Development only",
        )
        import_pdf(writer, store, revision.id, lambda: BytesIO(PDF))
        SourceRepository(db).grant_original_read(revision_id=revision.id, principal_id=principal)
        yield db, reader, store, revision.id


def test_reproduce_literal_baseline_without_model_or_implicit_access(benchmark, service_factory, monkeypatch):
    db, reader, store, revision = benchmark
    expected = Path(__file__).resolve().parents[1] / "evaluation" / "literal_v1.json"
    raw = measure(reader, store, revision, numeric_boundaries=False)
    assert raw == json.loads(expected.read_text(encoding="utf-8"))
    current = measure(reader, store, revision)
    assert current["metrics"] == {
        "positive_queries": 16, "missed_queries": 4, "abstention_queries": 8, "false_answers": 0,
        "expected_passages": 17, "returned_passages": 13, "correct_passages": 13,
    }
    assert [r["id"] for r in current["cases"] if r["expected"] != r["returned"]] == [
        "q05", "q06", "q07", "q08",
    ]
    hits = search_pdf(reader, store, revision, "10 days")
    assert [p.number for p in hits.passages] == ["2.1"]
    assert hits.passages[0].matched_lines[0].page == 2
    assert not search_pdf(reader, store, revision, "0 days").passages
    for table in ("model_execution", "knowledge_atom", "verification_job"):
        assert db.execute(f"SELECT count(*) FROM esku.{table}").fetchone() == (0,)
    _, other = service_factory(Service.READER)
    monkeypatch.setattr(store, "get", lambda *_: pytest.fail("Opened without a grant"))
    with pytest.raises(SourceAccessDenied):
        measure(other, store, revision)
    assert withdraw_pdf(db, revision)
    with pytest.raises(SourceAccessDenied):
        measure(reader, store, revision)


def test_numeric_boundaries_keep_source_positions_and_allow_raw_substrings():
    for text in ("110 days", "1.10 days", "1,10 days", "-10 days", "−10 days", "2e10 days",
                 "1/10 days", "+10 days", "5e-10 days"):
        assert _position(text, "10 days", True) == -1
        assert _position(text, "10 days", False) >= 0
    for text in ("10.5", "10,7", "100", "10/12", "10e-9"):
        assert _position(text, "10", True) == -1
    for text in ("110 days then 10 days.", "1.10 days or 10 days."):
        assert _position(text, "10 days", True) == text.rindex("10 days")
    assert _position("wait 10.", "10", True) == 5
    assert _position("at -10 days", "-10 days", True) == 3
    assert _position("the limit is 10.5", "10.5", True) == 13
