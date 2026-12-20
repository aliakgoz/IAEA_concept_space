"""Current access, phrase boundaries and ambiguous tasks for the local lookup."""

import pytest
from semantic_fixture import training

from core.knowledge_model.source import OriginalContent, Permission, SourceIntegrityError
from core.source_traceability.archive import SourceAccessDenied
from evaluation import semantic_reference as ref
from evaluation.concept_reference import CONCEPTS
from evaluation.layout_reference import Line, make_document
from evaluation.topic_queries import TOPIC_CLAUSES, TOPIC_MASKS
from infrastructure import concept_pointers, topic_search
from infrastructure.pdf_import import withdraw_pdf
from infrastructure.postgresql.services import Service
from infrastructure.topic_search import GAP, compile_queries, scan, search_block

COMPILED = compile_queries(CONCEPTS, TOPIC_CLAUSES, TOPIC_MASKS)


def results(text, compiled=COMPILED):
    names = {c.id: c.key.split(".")[-1] for c in CONCEPTS}
    return {names[key]: (label, cues, caution)
            for key, label, cues, caution in search_block(text, compiled)}


def test_paired_terms_respect_word_sentence_and_distance_boundaries():
    assert results("Complexity determines the level of detail.")["grading"][:2] == (
        False, ("Control effort in proportion to risk",))
    assert "grading" in results("Extent of " + "work " * GAP + "risk")
    assert "grading" not in results("Extent of " + "work " * (GAP+1) + "risk")
    for fragment in ("Redesign the controls.", "The risks are proportionless.", "Show the degree of care. Risk is low.",
                     "Show the level of detail; risk is under study."):
        assert "grading" not in results(fragment)
    assert results("There is no graded approach.")["grading"] == (True, (), True)
    assert results("Safety assessment. Safety assessment.")["assessment"] == (True, (), False)
    assert "assessment" not in results("Safety assessments are on file.")
    assert "regulator" not in results("Never run a shell. A regulator called a meeting.")


def test_identify_the_thing_that_is_independent():
    initial = compile_queries(CONCEPTS, TOPIC_CLAUSES)
    text = "Provide a report for independent verification and regulatory review."
    assert "regulator" in results(text, initial)
    assert "regulator" not in results(text)
    assert "verification" in results(text)
    assert "regulator" not in results("A regulatory team carries out an independent assessment.")
    assert "regulator" in results("The independent regulator requests an independent assessment.")
    assert "regulator" in results("A regulator must be protected from undue influence.")
    assert "regulator" in results("An independent review examines regulatory independence.")


def test_reject_incomplete_or_executable_patterns():
    for bad in (("nroks.topic.unknown", "Check", "alpha", "beta"),
                (TOPIC_CLAUSES[0][0], "Check", "alpha|.*", "beta")):
        with pytest.raises(ValueError):
            compile_queries(CONCEPTS, (*TOPIC_CLAUSES, bad))
    with pytest.raises(ValueError):
        compile_queries(CONCEPTS, TOPIC_CLAUSES, TOPIC_MASKS*2)


def test_locator_requires_current_grant_and_never_creates_pointers(
        source_database, service_factory, s3, create_bucket, monkeypatch):
    pdf = make_document([[Line("h", 44, 374, "Requirement 7: Inspection", 19),
                          Line("a", 44, 305, "1.1. Keep records of decisions."),
                          Line("b", 44, 246, "1.2. Consider hazards and complexity.")]])
    monkeypatch.setattr(ref, "PDF", pdf)
    monkeypatch.setattr(ref, "ORIGINAL", OriginalContent.from_bytes(pdf))
    monkeypatch.setattr(ref, "VERSION", "subject-lookup/1")
    monkeypatch.setattr(ref, "RIGHTS", ref.RIGHTS.model_copy(update={
        "ai_processing": Permission.PROHIBITED, "redistribution": Permission.PROHIBITED,
        "basis": "Private reading and local navigation only."}))
    with training(source_database, service_factory, s3, create_bucket) as (db, reader, store, rev, _):
        args = (store, rev, ref.ORIGINAL, CONCEPTS, TOPIC_CLAUSES)
        held = scan(reader, *args)
        assert held.excluded == {"page": 2} and not held.hits
        for module in (topic_search, concept_pointers):
            monkeypatch.setattr(module, "page_screen", lambda *_: "no_flag")
        report = scan(reader, *args, masks=TOPIC_MASKS)
        assert report == scan(reader, *args, masks=TOPIC_MASKS)
        assert len(report.eligible) == 2 and len(report.hits) == 1
        item = report.hits[0]
        assert item.selection.paragraph == "1.1" and item.selection.unit == "Requirement 7"
        assert item.cues and not item.label and "Keep records" not in str(report)
        assert scan(reader, *args).policy != report.policy
        with pytest.raises(SourceIntegrityError):
            scan(reader, store, rev, OriginalContent.from_bytes(b"different"), CONCEPTS, TOPIC_CLAUSES)
        other = service_factory(Service.READER)[1]
        with pytest.raises(SourceAccessDenied):
            scan(other, *args)
        for table in ("concept_pointer", "knowledge_atom", "model_execution"):
            assert db.execute("SELECT count(*) FROM esku." + table).fetchone() == (0,)
        assert withdraw_pdf(db, rev)
        monkeypatch.setattr(store, "get", lambda *_: pytest.fail("Read after withdrawal"))
        with pytest.raises(SourceAccessDenied):
            scan(reader, *args)
