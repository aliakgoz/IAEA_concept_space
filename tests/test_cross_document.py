"""Cross-document retrieval, withheld suggestions, reference isolation and access checks."""

from pathlib import Path

import pytest

from core.knowledge_model.source import SourceIntegrityError
from core.source_traceability.archive import SourceAccessDenied
from evaluation import cross_document as cross
from evaluation.cross_document_source import BODIES, TITLES, publication
from evaluation.paragraph_source import TEXTS
from measure_cross_document import corpus, observe
from scripts.paragraph_worker import score


def test_replay_frozen_corpus_and_no_overlap():
    assert len(BODIES) == len(set(BODIES.values())) == 84
    assert not set(BODIES.values()).intersection(TEXTS.values())
    assert len({publication(k).ORIGINAL.sha256 for k in TITLES}) == 3
    report = cross.grade(cross.recorded())
    assert report["result"] == "5a9fe3b08f464229f4a95b0cfc52d9cd109779aa23def7d063c6ff8dd3572030"
    assert report["stats"] == dict(
        total=84, known=60, outside=24, first=50, three=59, proposed=51, correct_proposed=44,
        held_correct=6, held_outside=21, held_known=12, closest=62, closest_three=77,
        outside_closest=21, components=23, singletons=14, homogeneous=19, outside_subjects=8,
        recovered=7, recovered_and_held=5)
    rows = {r["key"]: r for r in report["rows"]}
    assert rows["A/1.4"]["route"] == "review" and not rows["A/1.4"]["known"]
    assert rows["B/2.4"]["route"] == "withhold" and rows["B/2.4"]["correct"]
    assert all(row["key"][0] != peer[0] for row in rows.values() for peer in row["neighbours"])
    assert all(i in rows[j]["reciprocal"] for i in rows for j in rows[i]["reciprocal"])
    assert {"A/5.2", "A/7.1"}.issubset(set(report["groups"][13]))


def test_no_fresh_labels_or_profile_scores_in_neighbour_graph(monkeypatch):
    raw = cross.recorded()
    original = Path.open

    def guarded(path, *args, **kwargs):
        if path.name == "cross_document_judgments_v1.json":
            pytest.fail("Fresh labels used at prediction time")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guarded)
    result = cross.predict(raw)
    assert all("target" not in row for row in result["rows"])
    docs = [x.split("/")[0] for x in BODIES]
    order, _, groups = cross.neighbours(raw["near"], docs)
    assert result["groups"] == [[list(BODIES)[i] for i in group] for group in groups]
    assert all(i not in row and len(row) == 3 for i, row in enumerate(order))
    with pytest.raises(ValueError):
        cross.neighbours(raw["near"], ["A"] * 84)


def test_reject_invalid_transfer_and_mismatched_receipts(tmp_path):
    for t in [list(TEXTS.values()), list(BODIES.values())[::-1], ["substitution"]]:
        with pytest.raises(ValueError, match="batch"):
            score(None, t, tmp_path, transfer=True)
    with pytest.raises(ValueError, match="batch"):
        score(None, list(BODIES.values()), tmp_path)
    for key, val in (("texts", []), ("runs", []), ("policy", "other"), ("keys", [])):
        with pytest.raises(ValueError):
            cross.predict({**cross.recorded(), key: val})
    r = cross.recorded()
    r["runs"][2]["input_refs"] = r["runs"][0]["input_refs"]
    with pytest.raises(ValueError, match="execution"):
        cross.predict(r)
    r = cross.recorded()
    r["near"][0][1] = 0.0
    with pytest.raises(ValueError, match="similarities"):
        cross.predict(r)
    r = cross.recorded()
    r["scores"][0] = [float("inf")]
    with pytest.raises(ValueError):
        cross.predict(r)


def test_all_three_authorizations_required(source_database, service_factory, s3, create_bucket):
    with corpus(source_database, service_factory, s3, create_bucket) as (sources, db, principal):
        def deny(*args, **kwargs):
            pytest.fail("Ineligible batch dispatched")

        with pytest.raises(SourceIntegrityError):
            observe(sources[::-1], deny)

        def revoke(texts, *, transfer):
            assert transfer and texts == list(BODIES.values())
            db.execute("DELETE FROM esku.original_read_grant WHERE revision_id=%s AND principal_id=%s",
                       (sources[1][2], principal))
            return "discarded"

        with pytest.raises(SourceAccessDenied):
            observe(sources, revoke)
        with pytest.raises(SourceAccessDenied):
            observe(sources, deny)
