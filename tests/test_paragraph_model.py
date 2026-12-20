"""Replay original English development measurements without loading weights in CI."""

import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from core.knowledge_model.entailment import fingerprint
from core.knowledge_model.source import Permission, SourceIntegrityError
from core.source_traceability.archive import SourceAccessDenied
from evaluation import paragraph_source as source
from evaluation.concept_reference import CONCEPTS
from evaluation.paragraph_evaluation import NAMES, evaluate
from infrastructure import paragraph_view
from infrastructure.paragraph_view import run_authorized
from scripts.paragraph_worker import PROFILES, score
from semantic_fixture import training

EXPECTED = {k: fingerprint(t) for k, t in source.TEXTS.items()}
RECORDED = Path(__file__).parents[1] / "evaluation/paragraph_model_en_v1.json"


def test_replay_paragraph_ranking():
    data = json.loads(RECORDED.read_bytes())
    report = evaluate(data)
    assert report["result"] == "bec8035e57a79b29afcc2876d60050da52df6b03d0ce4dfa534d88c14edbe499"
    totals = report["totals"]
    assert (totals["known"], totals["outside"], totals["links"], totals["multi"]) == (48, 8, 56, 8)
    assert (totals["dense_1"], totals["dense_3"], totals["dense_links_3"]) == (44, 47, 54)
    assert (totals["ranked_1"], totals["ranked_3"], totals["ranked_links_3"], totals["both_3"]) == (43, 46, 53, 7)
    assert (totals["near_1"], totals["near_3"], totals["outside_near_1"], totals["outside_near_3"]) == (48, 52, 6, 7)
    assert totals["mutual"] == totals["mutual_shared"] == 16
    rows = {r["number"]: r for r in report["rows"]}
    assert ["5.3", "7.1"] in report["mutual"]
    assert rows["5.4"]["near"][0] == "10.1" and "grading" not in rows["5.4"]["dense"]
    assert rows["1.2"]["shared"] == [] and "1.2" in rows["2.2"]["shared"]
    for number, r in rows.items():
        assert number not in r["near"] and len(set(r["near"])) == 3
        if r["known"]:
            assert all(CONCEPTS[NAMES.index(t)].name.lower() not in source.TEXTS[number].lower()
                       for t in r["targets"])
        else:
            assert r["targets"][0].startswith("@") and len(r["ranked"]) == 5


def test_reject_unexpected_source_or_invalid_outputs(tmp_path):
    with pytest.raises(ValueError, match="batch"):
        score(None, list(reversed(source.TEXTS.values())), tmp_path)
    for k, value in (("texts", []), ("runs", []), ("keys", ["other"]), ("dense", [])):
        data = json.loads(RECORDED.read_bytes())
        data[k] = value
        with pytest.raises(ValueError):
            evaluate(data)
    for k in ("scores", "near"):
        data = json.loads(RECORDED.read_bytes())
        data[k][0][1] = float("nan") if k == "scores" else 0.0
        with pytest.raises(ValueError):
            evaluate(data)
    data = json.loads(RECORDED.read_bytes())
    data["runs"][-1]["input_refs"] = data["runs"][0]["input_refs"]
    with pytest.raises(ValueError, match="execution"):
        evaluate(data)


def test_pdf_body_integrity_and_revocation(source_database, service_factory, s3, create_bucket, monkeypatch):
    with training(source_database, service_factory, s3, create_bucket, ref=source) as (db, reader, store, rev, _):
        calls = []
        args = reader, store, rev
        view, _ = run_authorized(*args, EXPECTED, calls.append)
        assert calls == [tuple(source.TEXTS.values())]
        assert view.original == source.ORIGINAL.sha256
        assert [a["number"] for a in view.evidence if len(a["blocks"]) > 1] == [
            "1.2", "1.4", "2.3", "3.3", "8.1", "11.2", "14.2"]
        assert len({p["statement"] for a in view.evidence for p in a["positions"]}) == 167
        with pytest.raises(SourceIntegrityError):
            run_authorized(*args, {**EXPECTED, "1.2": fingerprint("different")}, calls.append)
        with monkeypatch.context() as m:
            m.setattr(paragraph_view, "page_screen", lambda *_: "hold")
            with pytest.raises(SourceIntegrityError):
                run_authorized(*args, EXPECTED, calls.append)

        def revoke(_):
            db.execute("DELETE FROM esku.original_read_grant WHERE revision_id = %s", (rev,))
            return "never return this"

        with pytest.raises(SourceAccessDenied):
            run_authorized(*args, EXPECTED, revoke)
        with pytest.raises(SourceAccessDenied):
            run_authorized(*args, EXPECTED, calls.append)
        assert len(calls) == 1


def test_read_permission_alone_cannot_start_inference(source_database, service_factory, s3, create_bucket, monkeypatch):
    monkeypatch.setattr(source, "RIGHTS", source.RIGHTS.model_copy(update={"ai_processing": Permission.PROHIBITED}))
    with training(source_database, service_factory, s3, create_bucket, ref=source) as (_, reader, store, rev, _):
        with pytest.raises(SourceAccessDenied):
            run_authorized(reader, store, rev, EXPECTED, lambda _: pytest.fail("Unexpected model dispatch"))


def test_worker_dispatch_and_checkpoint_content(tmp_path):
    # Check the precise text given to both model calls, without a model runtime in CI.
    raw = json.loads(RECORDED.read_bytes())

    class Stub:
        version = raw["version"]

        def __init__(self):
            self.executions = []

        def encode(self, texts):
            assert texts == (list(source.TEXTS.values()) if not self.executions else PROFILES)
            receipt = raw["runs"][len(self.executions)]
            self.executions.append(SimpleNamespace(model_dump=lambda mode: receipt))
            return [SimpleNamespace(dense=np.array([1.0])) for _ in texts]

        def score(self, pairs):
            assert all(profile in PROFILES and body in source.TEXTS.values() for profile, body in pairs)
            raise InterruptedError()

    fixture = Stub()
    texts = list(source.TEXTS.values())
    with pytest.raises(InterruptedError):
        score(fixture, texts, tmp_path)
    assert len(fixture.executions) == 2
    resumed = Stub()
    with pytest.raises(InterruptedError):
        score(resumed, texts, tmp_path)
    assert resumed.executions == []
    checkpoint = tmp_path / "embeddings.json"
    saved = json.loads(checkpoint.read_bytes())
    saved["matrix"][0][0] = 0.0
    checkpoint.write_text(json.dumps(saved))
    with pytest.raises(ValueError, match="digest mismatch"):
        score(resumed, texts, tmp_path)
