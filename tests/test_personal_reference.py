import psycopg
import pytest

from core.knowledge_model.source import OriginalContent, Permission, SourceDocument, SourceIntegrityError, SourceRights
from core.source_traceability.archive import SourceAccessDenied
from infrastructure.iaea_files import FILES, local_status, match_file, reviewed_files
from infrastructure.iaea_hierarchy import citations, hierarchy, register_hierarchy
from infrastructure.page_terms import page_index
from infrastructure.pdf_import import approve_pdf
from infrastructure.pdf_parser import PdfLimits, _check_envelope, _line_cap
from infrastructure.pdf_search import _position, search_pdf
from infrastructure.postgresql.services import Service


def test_personal_review_is_bounded_and_passive(tmp_path):
    rows = reviewed_files()
    assert (len(rows), sum(r.pages for r in rows)) == (19, 1946)
    assert sum(r.pages for r in rows if r.copy_allowed) == 1698
    assert {r.code for r in rows if not r.copy_allowed} == {"SSR-1", "SSR-4", "NSS No. 20"}
    assert len({r.url for r in rows}) == len(rows)
    assert all(match_file(r.original) == r for r in rows)
    assert match_file(OriginalContent.from_bytes(b"different bytes")) is None
    path = tmp_path / "changed.jsonl"
    path.write_bytes(FILES.read_bytes().replace(b'"copy_allowed":false', b'"copy_allowed":true'))
    with pytest.raises(SourceIntegrityError, match="Unreviewed"):
        reviewed_files(path)
    assert all(d["verification"] == "not_checked" for d in local_status()["files"])
    (tmp_path / "01.pdf").write_bytes(b"not the reviewed original")
    (tmp_path / "02.pdf").symlink_to(tmp_path / "01.pdf")
    status = local_status(tmp_path)
    assert status["ai_processing"] == status["external_model"] == status["redistribution"] == "withheld"
    assert status["files"][0]["verification"] == "changed"
    assert all(r["verification"] == "missing_or_unsafe" for r in status["files"][1:])


def test_reviewed_limits_do_not_widen_unreviewed_input():
    rows = reviewed_files()
    assert _line_cap(PdfLimits(), rows[3]) == 40000
    assert _line_cap(PdfLimits(), rows[0]) == _line_cap(PdfLimits(), None) == 30000
    assert _line_cap(PdfLimits(lines=120), rows[3]) == 120
    assert _line_cap(PdfLimits(reviewed_line_cap=1000), rows[3]) == 1000
    for field in ({"lines": 40000}, {"reviewed_line_cap": 40001}):
        with pytest.raises(ValueError):
            PdfLimits(**field)
    with pytest.raises(SourceIntegrityError, match="encryption"):
        _check_envelope(b"%PDF-1.6\n/Encrypt\n", PdfLimits())


def test_reviewed_file_requires_correct_edition_and_separate_permission(source_database, service_factory):
    actor, _ = service_factory(Service.SOURCE)
    refs = {v.code: v for v in citations(hierarchy())}
    rows = reviewed_files()
    with psycopg.connect(source_database, autocommit=True) as admin:
        register_hierarchy(admin)
        def permit(file, *, lang="en", citation=None, **kwargs):
            return approve_pdf(admin, citation_id=citation or refs[file.code].id,
                               principal_id=actor, document=SourceDocument(key="fixture:metadata-only"),
                               edition_key="review", original=file.original, language=lang,
                               rights=SourceRights(collection=Permission.ALLOWED, basis="Metadata test", **kwargs))
        for file in rows:
            if not file.copy_allowed:
                with pytest.raises(SourceAccessDenied, match="Viewing only"):
                    permit(file)
        for action in ("ai_processing", "redistribution"):
            with pytest.raises(SourceAccessDenied, match="Personal-use"):
                permit(rows[0], **{action: Permission.ALLOWED})
        with pytest.raises(SourceIntegrityError, match="English edition"):
            permit(rows[0], lang="es")
        with pytest.raises(SourceIntegrityError, match="English edition"):
            permit(rows[0], citation=refs[rows[1].code].id)
        assert admin.execute("SELECT count(*) FROM esku.pdf_permit").fetchone() == (0,)
        rev = permit(rows[0], ai_processing=Permission.PROHIBITED, redistribution=Permission.PROHIBITED)
        assert rev.source_url == rows[0].url
        assert rev.rights.ai_processing == rev.rights.redistribution == Permission.PROHIBITED
        assert admin.execute("SELECT count(*) FROM esku.source_revision").fetchone() == (0,)


def test_page_consensus_uses_two_independent_readers_on_one_page():
    index = page_index(["infor-\nmation \ufffd note note", "", "only"],
                       ["information later", "", "other"], ["information", "later", "other"], pages=3)
    assert index["postings"] == {"information": [1], "other": [3]}
    assert index["empty"] == [2]
    assert index["review"] == [1, 2, 3]
    with pytest.raises(SourceIntegrityError):
        page_index(["A"], ["B"], [], pages=1)


def test_full_terms_skip_earlier_substrings_preserving_numeric_checks():
    example = "redesign designs design_code design."
    assert _position(example, "design", True) == 2
    assert _position(example, "design", True, whole_words=True) == example.rindex("design")
    assert _position("safety assessments", "safety assessment", True, whole_words=True) == -1
    assert _position("risk, safety.", "safety", True, whole_words=True) == 6
    assert _position("güvenlikten", "güvenlik", True, whole_words=True) == -1
    assert _position("at -10 days", "10 days", True, whole_words=True) == -1
    with pytest.raises(ValueError, match="Boolean"):
        search_pdf(None, None, None, "term", whole_words=1)
