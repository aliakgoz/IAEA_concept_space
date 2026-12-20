"""Separate intent retrieval, private evidence navigation and claim verification."""

import hashlib
import json
from pathlib import Path

import psycopg
import pytest
from semantic_fixture import rebind, restore_training, training

from core.knowledge_model.execution import ModelExecution
from core.knowledge_model.source import OriginalContent, Permission, SourceIntegrityError
from core.source_traceability.archive import SourceAccessDenied
from evaluation import semantic_reference as ref
from evaluation.concept_reference import CONCEPTS, LIMIT, QUERIES, REFERENCE
from evaluation.layout_reference import Line, make_document
from infrastructure import concept_pointers as cp
from infrastructure.bge import VERSION, digest
from infrastructure.pdf_import import withdraw_pdf
from infrastructure.postgresql.knowledge_repository import KnowledgeRepository
from infrastructure.postgresql.services import Service
from infrastructure.semantic_review import Request, review
from scripts.measure_concept_search import describe, grade, rank


def test_intent_scores_and_model_inputs():
    raw = (Path(__file__).resolve().parents[1] / "evaluation/concepts_en_v1.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "10fb170fa26ad609503396501c6a4c4da95de4587368f0b4c8083d1d373631e2"
    data = json.loads(raw)
    assert data["reference"] == REFERENCE
    assert data["model"] == digest([VERSION, "cpu"])
    profiles = {c.key: describe(c) for c in CONCEPTS}
    assert len(profiles) == 20 and LIMIT == 5
    assert {target for _, target in QUERIES if target} == {k.split(".")[-1] for k in profiles}
    questions = [q for q, _ in QUERIES]
    pairs = [(q, profiles[v["topic"]]) for q, row in zip(questions, data["rows"], strict=True) for v in row]
    runs = [ModelExecution.model_validate_json(json.dumps(v)) for v in data["runs"]]
    assert all(v.provider == "local/cpu" and v.configuration_version == data["model"] for v in runs)
    assert [v.input_refs for v in runs] == [(digest(t),) for t in [list(profiles.values()), questions, pairs]]
    assert sum(v.tokens.input_tokens for v in runs) == 7568
    assert grade(data["rows"]) == data["stats"] == dict(
        positive=22, literal_label=0, dense_first=21, top_five=22, reranked_first=22,
        correct_above_half=3, unsupported=6, unsupported_above_half=0)
    with pytest.raises(ValueError):
        grade(data["rows"][:-1])
    data["rows"][0][1] = data["rows"][0][0]
    with pytest.raises(ValueError):
        grade(data["rows"])
    for inputs in ([], [" "], ["two\nlines"], ["a" * 257], ["a"] * 33):
        with pytest.raises(ValueError):
            rank(None, inputs)


def test_private_subject_navigation_after_restore(
        source_database, service_factory, s3, create_bucket, monkeypatch, restore_database, request):
    pdf = make_document([[Line("h", 44, 374, "Requirement 7: Work allocation", 19),
                          Line("a", 44, 305, "1.1. The director assigns a team to the review."),
                          Line("b", 44, 246, "1.2. The team records each decision.")]])
    monkeypatch.setattr(ref, "PDF", pdf)
    monkeypatch.setattr(ref, "ORIGINAL", OriginalContent.from_bytes(pdf))
    monkeypatch.setattr(ref, "VERSION", "topic-fixture/1")
    monkeypatch.setattr(ref, "RIGHTS", ref.RIGHTS.model_copy(update={
        "ai_processing": Permission.PROHIBITED, "redistribution": Permission.PROHIBITED,
        "basis": "Read and organize locally. Deny model use and redistribution."}))
    topics = (CONCEPTS[1], CONCEPTS[3])
    a, b = [cp.Selection(concept=c.id, paragraph="1.1", page=1, unit="Requirement 7") for c in topics]
    with training(source_database, service_factory, s3, create_bucket) as (db, reader, store, revision, _):
        for c in topics:
            KnowledgeRepository(db).register_concept(c)
        args = (reader, store, revision, ref.ORIGINAL)
        with pytest.raises(SourceIntegrityError, match="unreviewed"):
            cp.pointers(*args, topics, (a,), register=True)
        monkeypatch.setattr(cp, "page_screen", lambda *_: "hold")
        with pytest.raises(SourceIntegrityError, match="Held"):
            cp.pointers(*args, topics, (a,), register=True)
        monkeypatch.setattr(cp, "page_screen", lambda *_: "no_flag")
        for change in ({"page": 2}, {"unit": "Requirement 2"}, {"paragraph": "2.5"}):
            with pytest.raises(SourceIntegrityError):
                cp.pointers(*args, topics, (b, a.model_copy(update=change)), register=True)
        with pytest.raises(ValueError):
            cp.pointers(*args, topics, (a, a), register=True)
        with pytest.raises(SourceIntegrityError):
            cp.pointers(reader, store, revision, OriginalContent.from_bytes(b"different"), topics, (a,))
        assert cp.for_concept(*args, topics[0]) == ()
        with pytest.raises(SourceIntegrityError, match="Missing"):
            cp.pointers(*args, topics, (a,))
        saved = cp.pointers(*args, topics, (a, b), register=True)
        assert saved[0].block == saved[1].block and saved[0].fingerprint != saved[1].fingerprint
        assert all(p.status == "proposed" and p.locations[0].page == 1 for p in saved)
        assert cp.pointers(*args, topics, (a, b), register=True) == saved
        changed = topics[0].model_copy(update={"definition": "A different topic."})
        with pytest.raises(SourceIntegrityError, match="changed"):
            cp.for_concept(*args, changed)
        assert db.execute("SELECT count(*) FROM esku.concept_pointer").fetchone() == (2,)
        with pytest.raises(SourceAccessDenied):
            review(reader, store, Request(revision=revision, query="Who assigns the team?", candidates=("1.1",)))
        other = service_factory(Service.READER)[1]
        with other.connect(Service.READER) as conn:
            assert conn.execute("SELECT * FROM esku.concept_pointer").fetchall() == []
        with reader.connect(Service.READER) as conn:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute("DELETE FROM esku.concept_pointer")
        recovered = rebind(reader, restore_training(db, source_database, restore_database, request))
        assert cp.for_concept(recovered, store, revision, ref.ORIGINAL, topics[0]) == saved[:1]
        for table in ("knowledge_atom", "atom_concept", "model_execution"):
            assert db.execute("SELECT count(*) FROM esku." + table).fetchone() == (0,)
        assert withdraw_pdf(db, revision)
        with reader.connect(Service.READER) as conn:
            assert conn.execute("SELECT * FROM esku.concept_pointer").fetchall() == []
        with pytest.raises(SourceAccessDenied):
            cp.for_concept(*args, topics[0])
