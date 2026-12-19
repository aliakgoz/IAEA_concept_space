"""Grade the fixed transfer data offline, then check constraints on separate examples."""

import hashlib
import json
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pytest
from semantic_fixture import training

from core.knowledge_model.entailment import Claim, Context, Distribution, Votes, fingerprint
from core.knowledge_model.execution import ExecutionOutcome, ModelExecution
from core.knowledge_model.source import SourceIntegrityError
from core.source_traceability.archive import SourceAccessDenied
from core.source_traceability.support import compare
from evaluation import inference_reference as development, semantic_reference as search
from evaluation import transfer_reference as ref
from evaluation.entailment_probe import claims
from evaluation.hybrid import metrics
from evaluation.transfer_probe import grade
from infrastructure.bge import MODELS, VERSION, digest
from infrastructure.hybrid_search import fuse
from infrastructure.local_nli import PROFILE
from infrastructure.pdf_import import withdraw_pdf
from infrastructure.semantic_review import Request, compare_evidence, is_question, reopen, review
from scripts.measure_entailment import run, save

BASE = Path(__file__).resolve().parents[1] / "evaluation"


def record(name, checksum):
    data = (BASE / name).read_bytes()
    assert hashlib.sha256(data).hexdigest() == checksum
    return json.loads(data)


RESULT = record("support_en_v1.json", "af68b75be2357aa57cc0ff9c20f724ddcf5f742d1fb04a15922ab47b621b3431")
SEARCH = record("questions_en_v1.json", "53f7fac9869b15fbf810cbd282953e8838b220cc90413aa67e70d664981f5f31")


def test_frozen_transfer_and_preserved_misses():
    assert ref.CHALLENGE == "11636e76d0591b1318c7a5ad6bc4aee9535d7c4362424ddebd246ab5094fca43"
    assert all(c.left != c.right or c.change for c in ref.CASES)
    assert not ({s for c in ref.CASES for s in (c.left, c.right)}
                & {s for c in development.CASES for s in (c.left, c.right)})
    assert grade(RESULT["samples"]) == RESULT
    prior, current = RESULT["development"], RESULT["transfer"]
    assert len(prior["rows"]) == 40 and len(current["rows"]) == 48
    assert [row["id"] for row, p in zip(prior["rows"], development.CASES, strict=True)
            if row["previous"] != p.expected] == [8, 15, 16, 17, 18]
    assert [row["id"] for row, p in zip(prior["rows"], development.CASES, strict=True)
            if row["agreed"] != p.expected] == [2, 3, 4, 15, 17, 18]
    assert [current["stats"][k]["correct"] for k in ("model", "previous", "rule", "agreed")] == [21, 30, 46, 38]
    assert current["stats"]["agreed"]["wrong_links"] == 0
    assert current["stats"]["agreed"]["missed"] == 10
    assert current["stats"]["rule"]["correct_direction"] == 10
    assert current["stats"]["agreed"]["correct_direction"] == 2
    assert current["input_tokens"] == 2372
    for row in current["rows"]:
        if row["agreed"] != "hold":
            assert row["agreed"] == row["rule"] == row["model"] and not row["reasons"]


def test_transfer_checkpoint_identity_and_tampering(tmp_path):
    checkpoint = tmp_path / "checkpoint"
    checkpoint.mkdir(mode=0o700)
    out = tmp_path / "replay.json"
    for i, sample in enumerate(RESULT["samples"]):
        key = checkpoint / (fingerprint([ref.CHALLENGE, PROFILE, i]) + ".json")
        save(key, sample)
    with pytest.raises(ValueError, match="Unexpected checkpoint"):
        run(None, checkpoint, out, max_new=0)
    assert run(None, checkpoint, out, max_new=0, transfer=True) == dict(reused=48, computed=0, complete=True)
    assert json.loads(out.read_text()) == RESULT
    bad = json.loads(out.read_text())["samples"]
    bad[1]["execution"]["key"] = bad[0]["execution"]["key"]
    with pytest.raises(ValueError, match="Repeated"):
        grade(bad)
    with pytest.raises(ValueError, match="measurement record"):
        grade(RESULT["samples"][::-1])


def _votes(a, b, forward="entailment", reverse="entailment"):
    def one(label):
        return Distribution(**{k: float(k == label) for k in ("entailment", "neutral", "contradiction")})

    return Votes(left=a.digest, right=b.digest, profile=PROFILE, forward=one(forward), reverse=one(reverse))


def _pair(first, second):
    a, b = claims(1, development.CASES[0])
    return a.model_copy(update={"text": first}), b.model_copy(update={"text": second})


def _compare(a, b, forward="entailment", reverse="entailment"):
    return compare(a, b, _votes(a, b, forward, reverse), profile=PROFILE, minimum=ref.MIN_SCORE)


@pytest.mark.parametrize("strong,weak", [
    ("at most 0.90", "less than 1"), ("at least 1.001", "more than 1"),
    ("more than 1", "at least 1"), ("less than 20", "at most 20"),
    ("exactly 12", "at most 12"), ("exactly 2", "more than 1.9999"),
    ("at least 50.0000000000000001", "at least 50.0000000000000000"),
])
def test_duration_is_strict_and_reversible(strong, weak):
    a, b = _pair(f"Users must wait {strong} hours.", f"Users shall wait {weak} hours.")
    assert _compare(a, b, reverse="neutral").assessment.candidate == "forward"
    assert _compare(b, a, forward="neutral").assessment.candidate == "reverse"
    wrong = _compare(a, b, "contradiction", "contradiction")
    assert wrong.rule == "forward" and wrong.assessment.candidate == "hold"
    assert wrong.assessment.reasons == ("model_disagrees",)
    assert _compare(a, b).assessment.candidate == "hold"


@pytest.mark.parametrize("x,y", [
    ("Users shall wait exactly 1 hour.", "Users shall wait less than 1 hour."),
    ("Users shall wait exactly 4 hours.", "Users shall wait more than 4 hours."),
    ("Users must wait at least 2 days.", "Users must wait at least 3 hours."),
    ("Workers must not wait at least 10 days.", "Workers must not wait at least 6 days."),
    ("Donors may wait at least 12 hours.", "Donors may wait at least 5 hours."),
    ("Users must wait at most 10 hours unless closed.", "Users must wait at most 12 hours unless closed."),
    ("Users must wait at most 5 days.", "Users must wait at least 2 days."),
    ("The crew shall start the motor.", "The crew shall stop the motor."),
    ("The guard shall check the driver.", "The guard must be checked by the driver."),
    ("The manager shall sign the notice.", "The notice shall be signed."),
    ("The guards shall store the notes.", "The notes must be stored near the guards."),
    ("The clerk must seal the file.", "The file must be sealed by the clerk and the lawyer."),
    ("If it rains, staff must inspect the road daily.", "Staff must inspect the road."),
    ("Users must wait at least 9 hours.", "Who must wait at least 9 hours?"),
])
def test_high_scores_cannot_override_unconfirmed_context(x, y):
    a, b = _pair(x, y)
    for pair in [("entailment", "entailment"), ("contradiction", "contradiction"), ("entailment", "neutral")]:
        result = _compare(a, b, *pair)
        assert result.rule == result.assessment.candidate == "hold"


def test_original_roles_context_and_direction_are_bound():
    a, b = _pair("The officer shall sign the statement.", "The statement must be signed by the officer.")
    verdict = _compare(a, b)
    assert verdict.assessment.candidate == "equivalent" and verdict.basis == "explicit_agent"
    for key in Context.model_fields:
        change = b.context.model_copy(update={key: None})
        assert _compare(a, b.model_copy(update={"context": change})).basis == key
    for change in ({"statements": (uuid4(),)}, {"revision": uuid4()}, {"text": a.text}):
        with pytest.raises(ValueError, match="Mismatched"):
            compare(a, b.model_copy(update=change), verdict.assessment.votes, profile=PROFILE, minimum=ref.MIN_SCORE)
    with pytest.raises(ValueError, match="Mismatched"):
        compare(b, a, verdict.assessment.votes, profile=PROFILE, minimum=ref.MIN_SCORE)


def test_question_coverage_and_input_binding():
    assert ref.DIGEST == "f3dcfabd0754ee53e64982349673366c6d2898e5c3b52cfb420e080d8cf40311"
    assert not ({q[1] for q in ref.QUERIES} & {q[1] for q in search.QUERIES})
    assert SEARCH["digest"] == ref.DIGEST and SEARCH["dataset"] == ref.VERSION
    assert SEARCH["protocol"] == search.PROTOCOL and SEARCH["original"] == search.ORIGINAL.sha256
    assert SEARCH["manifest"] == VERSION and SEARCH["device"] == "cpu"
    assert SEARCH["embedding_version"] == digest([VERSION, "cpu"])
    assert SEARCH["metrics"] == metrics(SEARCH["cases"])
    previous = json.loads((BASE / "hybrid_en_v2.json").read_text())
    assert SEARCH["evidence"] == previous["evidence"] and SEARCH["revision"] == previous["revision"]
    assert [i+1 for i, row in enumerate(SEARCH["cases"]) if not row["target"] and row["cutoff"]] == [15, 16]
    assert SEARCH["metrics"]["channels"]["reranked"]["first"] == 10
    texts = {f"{i}.{j}": v for i, (_, page) in enumerate(search.PAGES, 1) for j, v in enumerate(page, 1)}
    pairs = []
    for i, ((group, query, target), row) in enumerate(zip(ref.QUERIES, SEARCH["cases"], strict=True), 1):
        assert (row["id"], row["group"], row["target"]) == (i, group, target)
        assert is_question(query)
        channels = ("literal", "dense", "sparse", "multi", "graph")
        assert row["fused"] == fuse([row[k] for k in channels], 60, 5)
        assert len(set(row["fused"])) == 5 and set(row["scores"]) == set(row["fused"])
        assert all(0 <= x <= 1 for x in row["scores"].values())
        assert row["reranked"] == sorted(row["fused"], key=lambda k: -row["scores"][k])
        assert row["cutoff"] == [k for k in row["reranked"][:1] if row["scores"][k] >= .5]
        pairs.extend((query, texts[k]) for k in row["fused"])
    assert len(pairs) == SEARCH["pairs"] == 100
    inputs = [list(texts.values()) + [q for _, q, _ in ref.QUERIES], pairs]
    for raw, model, data in zip(SEARCH["executions"], MODELS.values(), inputs, strict=True):
        event = ModelExecution.model_validate_json(json.dumps(raw))
        assert event.input_refs == (digest(data),)
        assert model == (event.model_name, event.model_version)
        assert event.configuration_version == SEARCH["embedding_version"]
        assert event.outcome == ExecutionOutcome.SUCCEEDED
        assert event.tokens.input_tokens > 0 and event.cost.amount == 0


def test_question_disposition_and_exact_source_coverage(source_database, service_factory, s3, create_bucket):
    assert is_question(" Where is the manifest") and not is_question("The host shall explain the policy.")
    with training(source_database, service_factory, s3, create_bucket) as (_, reader, store, revision, _):
        cases = list(zip(ref.QUERIES, SEARCH["cases"], strict=True))
        earlier = json.loads((BASE / "hybrid_en_v2.json").read_text())["cases"]
        cases.extend((search.QUERIES[i], earlier[i]) for i in (22, 23))
        for (_, phrase, _), row in cases:
            ordered = tuple(row["reranked"])
            ticket = Request(revision=revision, query=phrase, candidates=ordered)
            receipt, items = review(reader, store, ticket)
            assert reopen(reader, store, receipt) == items
            assert tuple(item.number for item in items) == ordered
            for item in items:
                assert item.disposition == "answer_review" and not item.check.complete
                evidence = SEARCH["evidence"][item.number]
                assert evidence["block"] == str(item.block)
                assert evidence["lines"] == [
                    dict(page=x.page, line=x.line, box=list(x.box), statement=str(x.statement.id))
                    for x in item.lines]


def test_pair_reopens_original_assertions_and_rechecks_permission(
        source_database, service_factory, s3, create_bucket, monkeypatch):
    context = claims(1, development.CASES[0])[0].context
    with training(source_database, service_factory, s3, create_bucket) as (db, reader, store, revision, _):
        ticket = Request(revision=revision, query="Who is responsible?", candidates=("1.1", "1.2", "3.1"))
        receipt, items = review(reader, store, ticket)

        def anchored(item):
            return Claim(text=" ".join(a.fragment.text for a in item.lines), revision=revision,
                         statements=tuple(a.statement.id for a in item.lines), context=context)

        a, b, c = map(anchored, items)

        def compare_selected(left, right):
            return compare_evidence(reader, store, receipt, left, right, _votes(left, right),
                                    profile=PROFILE, minimum=ref.MIN_SCORE)

        assert compare_selected(a, b).assessment.candidate == "hold"
        with pytest.raises(SourceIntegrityError, match="Unmatched"):
            compare_selected(a, b.model_copy(update={"text": a.text}))
        with pytest.raises(SourceIntegrityError, match="different passages"):
            compare_selected(a, a)
        with monkeypatch.context() as patch:
            # Explicitly exercise different heading paths even for flat reading profiles.
            changed = replace(items[2], headings=items[0].headings + items[1].lines)
            patch.setattr("infrastructure.semantic_review.reopen", lambda *_: (*items[:2], changed))
            with pytest.raises(SourceIntegrityError, match="heading"):
                compare_selected(a, c)
        stale = receipt.model_copy(update={"policy": "scope-review/1"})
        with pytest.raises(SourceIntegrityError, match="Changed context"):
            reopen(reader, store, stale)
        assert withdraw_pdf(db, revision)
        with pytest.raises(SourceAccessDenied):
            compare_selected(a, b)
