"""Test current evidence, all 120 ranked candidates and recovery with real services."""

import json
from pathlib import Path

import pytest
from semantic_fixture import rebind, restore_training, training

from core.knowledge_model.source import SourceIntegrityError
from core.source_traceability.archive import SourceAccessDenied
from evaluation.semantic_reference import QUERIES
from infrastructure import semantic_review
from infrastructure.pdf_import import withdraw_pdf
from infrastructure.postgresql.services import Service
from infrastructure.semantic_review import Receipt, Request, reopen, review

BASE = Path(__file__).resolve().parents[1] / "evaluation"


def test_all_ranked_evidence_after_restore_and_revocation(
        source_database, service_factory, s3, create_bucket, restore_database, request, monkeypatch, tmp_path):
    prior = json.loads((BASE / "hybrid_en_v2.json").read_text())
    rows = json.loads((BASE / "entailment_en_v2.json").read_text())["retrieval"]["rows"]
    with training(source_database, service_factory, s3, create_bucket) as (db, reader, store, revision, _):
        decisions = []
        for case, (_, phrase, _), expected in zip(prior["cases"], QUERIES, rows, strict=True):
            order = tuple(case["reranked"])
            query = Request(revision=revision, query=phrase, candidates=order)
            receipt, items = review(reader, store, query)
            assert tuple(i.number for i in items) == order
            for item in items:
                assert not item.hold and item.check.model_dump(mode="json") == expected["checks"][item.number]
                source = prior["evidence"][item.number]
                assert str(item.block) == source["block"]
                assert [dict(page=a.page, line=a.line, box=list(a.box), statement=str(a.statement.id))
                        for a in item.lines] == source["lines"]
            decisions.append((receipt, items))
        assert sum(len(items) for _, items in decisions) == 120
        receipt, items = decisions[17]
        assert items[0].number == "2.2" and items[0].check.differences == ("modality",)
        assert items[0].lines[0].page == 2
        path = tmp_path / "private.json"
        path.write_text(receipt.model_dump_json())
        database = restore_training(db, source_database, restore_database, request)
        recovered = rebind(reader, database)
        saved = Receipt.model_validate_json(path.read_bytes())
        assert reopen(recovered, store, saved) == items
        for changed in ({"query": "Other words"}, {"candidates": saved.request.candidates[::-1]}):
            different = saved.request.model_copy(update=changed)
            with pytest.raises(SourceIntegrityError, match="Changed context"):
                reopen(recovered, store, saved.model_copy(update={"request": different}))
        _, stranger = service_factory(Service.READER)
        monkeypatch.setattr(store, "get", lambda *_: pytest.fail("unapproved object read"))
        with pytest.raises(SourceAccessDenied):
            reopen(stranger, store, saved)
        assert withdraw_pdf(db, revision)
        with pytest.raises(SourceAccessDenied):
            reopen(reader, store, saved)


def test_no_release_on_late_revocation_missing_blocks_or_page_holds(
        source_database, service_factory, s3, create_bucket, monkeypatch):
    with training(source_database, service_factory, s3, create_bucket) as (db, reader, store, revision, _):
        ticket = Request(revision=revision, query=QUERIES[18][1], candidates=("2.6",))
        with pytest.raises(ValueError, match="duplicate"):
            review(reader, store, ticket.model_copy(update={"candidates": ("2.6", "2.6")}))
        with pytest.raises(SourceIntegrityError):
            review(reader, store, ticket.model_copy(update={"candidates": ("99.1",)}))
        with monkeypatch.context() as patch:
            patch.setattr(semantic_review, "page_screen", lambda *_: "hold")
            _, held = review(reader, store, ticket)
            assert held[0].hold == "page_review" and held[0].check is None
        original = semantic_review.screen

        def withdraw(*args):
            result = original(*args)
            assert withdraw_pdf(db, revision)
            return result

        monkeypatch.setattr(semantic_review, "screen", withdraw)
        with pytest.raises(SourceAccessDenied):
            review(reader, store, ticket)
