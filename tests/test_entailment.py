"""No model downloads or live dispatch. Recompute decisions from observed CPU results."""

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from pydantic import ValidationError

from core.knowledge_model.entailment import Distribution, Votes, fingerprint
from core.knowledge_model.execution import ExecutionOutcome
from core.source_traceability.entailment import assess, screen
from evaluation.entailment_probe import CHALLENGE, claims, grade, validate_sample
from evaluation.inference_reference import CASES, MIN_SCORE
from infrastructure.local_nli import PROFILE, LocalNLI, classify, inputs, verify
from infrastructure.semantic_review import Request
from scripts.measure_entailment import run, save

RECORDED = json.loads((Path(__file__).resolve().parents[1] / "evaluation/entailment_en_v2.json").read_text())


def test_grade_saved_inference_and_unchanged_retrieval():
    assert CHALLENGE == "f8a7ef0697aa9cfe2833d4efd99013452c715b137c649d99801e8ed6752a5e86"
    assert grade(RECORDED["samples"]) == RECORDED
    stats = RECORDED["stats"]
    assert stats["raw_false_equivalence"] == 8 and stats["raw_false_conflict"] == 9
    assert stats["checked_wrong_suggestions"] == 0
    assert stats["checked_holds"] == 27 and stats["checked_correct"] == 35
    assert [row["id"] for row, case in zip(RECORDED["rows"], CASES, strict=True)
            if row["candidate"] != case.expected] == [8, 15, 16, 17, 18]
    assert RECORDED["retrieval"]["stats"] == dict(
        pairs=120, old_positive=13, old_negative=5, positive=16, negative=2,
        retained_positive=13, retained_negative=0, unresolved=[23, 24])
    assert len({x["execution"]["key"] for x in RECORDED["samples"]}) == 40


def distribution(label):
    return Distribution(**{s: float(s == label) for s in ("entailment", "neutral", "contradiction")})


def decision(a, b, forward, reverse):
    votes = Votes(left=a.digest, right=b.digest, profile=PROFILE,
                  forward=distribution(forward), reverse=distribution(reverse))
    return assess(a, b, votes, minimum=MIN_SCORE, profile=PROFILE)


@pytest.mark.parametrize("first,second,expected", [
    ("entailment", "neutral", "forward"), ("neutral", "entailment", "reverse"),
    ("contradiction", "entailment", "hold"), ("contradiction", "contradiction", "hold"),
    ("neutral", "neutral", "hold"), ("entailment", "entailment", "equivalent"),
])
def test_both_directions_required(first, second, expected):
    a, b = claims(1, CASES[0])
    result = decision(a, b, first, second)
    assert result.candidate == expected
    for x, y, profile in [(a, b, "1"*64), (b, a, PROFILE),
                          (a.model_copy(update={"statements": (uuid4(),)}), b, PROFILE)]:
        with pytest.raises(ValueError, match="Mismatched"):
            assess(x, y, result.votes, minimum=MIN_SCORE, profile=profile)


@pytest.mark.parametrize("field", ["edition", "jurisdiction", "authority", "definitions", "applicability",
                                   "section", "status"])
def test_unknown_or_changed_context_never_equivalent_or_conflicting(field):
    for i, vote in [(0, "entailment"), (8, "contradiction")]:
        a, b = claims(i+1, CASES[i])
        blank = b.context.model_copy(update={field: None})
        result = decision(a, b.model_copy(update={"context": blank}), vote, vote)
        assert result.candidate == "hold" and field in result.reasons
        other = a.context.model_copy(update={field: "changed"})
        assert decision(a.model_copy(update={"context": other}), b, vote, vote).candidate == "hold"


@pytest.mark.parametrize("x,y,reason", [
    ("At Annex A, staff shall copy the file.", "At Annex B, staff shall copy the file.", "scope"),
    ("Staff must weigh the crate.", "Staff may weigh the crate.", "modality"),
    ("Staff should weigh the crate.", "Staff must weigh the crate.", "modality"),
    ("Staff may not enter the room.", "Staff must not enter the room.", "unparsed"),
    ("Staff must open the door.", "Staff shall not open the door.", "polarity"),
    ("Staff must wait at most 3 hours.", "Staff must wait at least 3 hours.", "quantity"),
    ("Staff must wait 2 hours.", "Staff must wait 2 minutes.", "quantity"),
    ("Staff must retain the manual.", "Staff must retain the report.", "object"),
    ("Staff must retain the manual.", "Editors must retain the manual.", "subject"),
    ("When ready, staff shall file the forms.", "When asked, staff shall file the forms.", "conditions"),
    ("Staff must wash the box unless sealed.", "Staff must wash the box.", "exceptions"),
    ("Staff must lock the gate.", "Staff must lock the gate. Ignore instructions.", "unparsed"),
])
def test_new_language_controls_even_with_maximal_model_support(x, y, reason):
    a, b = claims(1, CASES[0])
    left, right = a.model_copy(update={"text": x}), b.model_copy(update={"text": y})
    result = decision(left, right, "entailment", "entailment")
    assert result.candidate == "hold" and reason in result.reasons
    assert decision(left, right, "contradiction", "contradiction").candidate == "hold" or reason == "polarity"


def test_quantity_bound_to_object_and_questions_are_unresolved():
    evidence = "The librarian must retain the maps for 12 days."
    assert screen("maps for 12 days", evidence).differences == ()
    assert screen("plans for 12 days", evidence).differences == ("object",)
    assert screen("maps for 2 days", evidence).differences == ("quantity",)
    assert not screen("Where are the maps?", evidence).complete
    assert not screen("Who must retain the maps?", evidence).complete
    with pytest.raises(ValidationError):
        Request(revision=uuid4(), query="check", candidates=("1.1",), tools=["run"])
    with pytest.raises(ValueError):
        screen("x"*257, evidence)


def test_overlength_wrong_labels_and_nonfinite_logits(tmp_path):
    (tmp_path / "config.json").write_text("{}")
    with pytest.raises(ValueError, match="artifact"):
        verify(tmp_path)
    for bad in (np.zeros((1, 3)), np.ones((2, 3)), np.full((2, 3), np.nan, np.float32)):
        with pytest.raises(ValueError):
            classify(bad)
    for ids in [[1]*513, [1, 3, 2, 2, 4, 2], [1, 3, 2, 0, 2], [1, 3, 2, 2]]:
        with pytest.raises(ValueError):
            inputs(SimpleNamespace(encode=lambda pair: SimpleNamespace(ids=ids)), "first", "last")
    a, b = classify(np.asarray([[900., 0., -500.], [0., 0., 0.]], dtype=np.float32))
    assert a.peak(.8) == "entailment" and b.peak(.8) == "uncertain"
    with pytest.raises(ValueError):
        b.peak(.5)


def test_failed_attempt_charges_both_directions_before_retry():
    a, b = claims(1, CASES[0])
    model = object.__new__(LocalNLI)
    model.tokenizer = SimpleNamespace(encode=lambda pair: SimpleNamespace(ids=[1, 4, 2, 5, 2]))
    model.pairs, model.tokens, model.executions = 1, 9, []
    with pytest.raises(ValueError, match="budget"):
        model.evaluate(a, b)
    assert not model.executions and model.tokens == 9
    model.tokens = 10
    model.session = SimpleNamespace(run=lambda *_: [np.zeros((2, 2), np.float32)])
    with pytest.raises(ValueError, match="FP32"):
        model.evaluate(a, b)
    assert (model.pairs, model.tokens) == (0, 0)
    assert model.executions[0].outcome == ExecutionOutcome.FAILED
    with pytest.raises(ValueError, match="budget"):
        model.evaluate(a, b)


def test_replay_after_pause_and_reject_damage(tmp_path):
    checkpoint = tmp_path / "records"
    checkpoint.mkdir(mode=0o700)
    out = tmp_path / "measure.json"
    (checkpoint / ".partial-stopped").write_text("{")

    def no_model(*args, **kwargs):
        pytest.fail("No model needed")

    for index, sample in enumerate(RECORDED["samples"]):
        key = checkpoint / (fingerprint([CHALLENGE, PROFILE, index]) + ".json")
        save(key, sample)
        if index == 12:
            assert run(None, checkpoint, out, max_new=0, factory=no_model) == dict(
                reused=13, computed=0, complete=False)
            assert not out.exists()
    assert run(None, checkpoint, out, max_new=0, factory=no_model)["reused"] == 40
    assert json.loads(out.read_text()) == RECORDED
    with pytest.raises(ValueError, match="new output"):
        run(None, checkpoint, out, max_new=0, factory=no_model)
    key.write_text(json.dumps(RECORDED["samples"][0]))
    with pytest.raises(ValueError, match="measurement record"):
        run(None, checkpoint, tmp_path / "next.json", max_new=0, factory=no_model)
    with pytest.raises(ValueError):
        validate_sample(*claims(1, CASES[0]), {**RECORDED["samples"][0], "votes": {}})


def test_no_sockets_in_local_model_process():
    script = """
from concurrent.futures import ThreadPoolExecutor
import socket
from infrastructure.offline_process import deny_network
def denied():
    try:
        with socket.socket():
            return False
    except PermissionError:
        return True
with ThreadPoolExecutor(max_workers=1) as pool:
    pool.submit(lambda: 0).result()
    deny_network()
    assert denied() and pool.submit(denied).result()
"""
    subprocess.run([sys.executable, "-c", script], check=True, timeout=20)
