"""Offline grading, real service integration, and failure probes without downloading weights."""

import json
import os
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

import numpy as np
import pytest
from semantic_fixture import training, vectors

from core.knowledge_model.execution import ExecutionOutcome, ModelExecution
from core.knowledge_model.source import Permission, SourceIntegrityError, SourceRevision, SourceRights
from core.source_traceability.archive import SourceAccessDenied
from evaluation import semantic_reference as ref
from evaluation.hybrid import metrics
from infrastructure.bge import (
    MODELS, VERSION, Representation, _inputs, _project, _providers, digest, verify,
)
from infrastructure.embedding_checkpoint import EmbeddingShards, resume_embeddings
from infrastructure.hybrid_search import (
    _approved, approved_passages, candidate_index, fuse, graph_candidates,
)
from infrastructure.pdf_import import withdraw_pdf
from infrastructure.pdf_search import search_pdf
from infrastructure.postgresql.services import Service

PATH = Path(__file__).resolve().parents[1] / "evaluation" / "hybrid_en_v2.json"
RECORD = json.loads(PATH.read_text(encoding="utf-8"))


def test_observed_local_rankings_and_failures():
    assert RECORD["digest"] == ref.DIGEST == "3eed160289307547156292fe99ccd1404eacf10406e61c601d6bcea3b0dd6ac9"
    assert RECORD["dataset"] == ref.QUERY_VERSION and RECORD["edition"] == ref.VERSION
    assert RECORD["original"] == ref.ORIGINAL.sha256
    assert RECORD["manifest"] == VERSION
    assert RECORD["embedding_version"] == digest([VERSION, "cpu"])
    assert RECORD["protocol"] == ref.PROTOCOL
    assert RECORD["metrics"] == metrics(RECORD["cases"])
    assert RECORD["indexed"] >= 18 and RECORD["pairs"] == 120
    for model, raw in zip(MODELS.values(), RECORD["executions"], strict=True):
        event = ModelExecution.model_validate_json(json.dumps(raw))
        assert model == (event.model_name, event.model_version)
        assert event.configuration_version == RECORD["embedding_version"]
        assert event.tokens.input_tokens > 0 and event.cost.amount == 0
    for i, (row, (group, _, target)) in enumerate(zip(RECORD["cases"], ref.QUERIES, strict=True), 1):
        assert (row["id"], row["group"], row["target"]) == (i, group, target)
        channels = ("literal", "dense", "sparse", "multi", "graph")
        assert all(set(row[k]) <= RECORD["evidence"].keys() for k in channels)
        assert row["fused"] == fuse([row[k] for k in channels], 60, 5)
        assert set(row["scores"]) == set(row["fused"])
        assert all(0 <= v <= 1 for v in row["scores"].values())
        assert row["reranked"] == sorted(row["fused"], key=lambda key: -row["scores"][key])
        assert row["cutoff"] == [k for k in row["reranked"][:1] if row["scores"][k] >= 0.5]
    data = RECORD["metrics"]["channels"]
    assert (data["literal"]["first"], data["fused"]["first"], data["reranked"]["first"]) == (8, 15, 16)
    assert data["cutoff"] == {"covered": 13, "first": 13, "negative_returns": 5}
    assert [c["id"] for c in RECORD["cases"] if not c["target"] and c["cutoff"]] == [18, 19, 20, 21, 22]
    assert RECORD["recovery"]["recovered"] == 8 and RECORD["recovery"]["verified"] == 18


def test_precision_and_input_guards(tmp_path):
    with pytest.raises(RuntimeError):
        _providers("cuda", ["CPUExecutionProvider"])
    assert _providers("cuda", ["CUDAExecutionProvider"])[0][1]["use_tf32"] == "0"
    with pytest.raises(ValueError, match="overlength"):
        _inputs(SimpleNamespace(encode=lambda _: SimpleNamespace(ids=[2]*513)), ["x"])
    (tmp_path / "encoder").mkdir()
    (tmp_path / "encoder/model.onnx").write_bytes(b"wrong revision")
    with pytest.raises(ValueError, match="Wrong model artifact"):
        verify(tmp_path)
    hidden = np.asarray([[0, 2], [1, 1], [3, 4], [2, 4], [1, 1]], dtype=np.float32)
    v = _project([0, 4, 4, 5, 2], hidden, np.asarray([1, 0]),
                 (np.asarray([[1, 0]]), 0), (np.eye(2), 0), "v")
    assert v.sparse == {4: 3, 5: 2} and len(v.tokens) == 4
    np.testing.assert_allclose(np.linalg.norm(v.tokens, axis=1), 1)


def test_prohibited_unknown_superseded_and_wrong_revision():
    for permission in Permission:
        revision = SourceRevision(
            document_id=ref.DOCUMENT.id, edition_key=ref.VERSION, original=ref.ORIGINAL,
            media_type="application/pdf", title="Training", language="en",
            rights=SourceRights(collection=Permission.ALLOWED, ai_processing=permission))
        row = (revision.model_dump_json(), None, None, None, None, None, None)
        if permission == Permission.ALLOWED:
            _approved(row, revision.id)
        else:
            with pytest.raises(SourceAccessDenied):
                _approved(row, revision.id)
        with pytest.raises(SourceAccessDenied):
            _approved(row[:-1] + (datetime.now(UTC),), revision.id)
        with pytest.raises(SourceAccessDenied):
            _approved(row, UUID(int=7))


def _vector(i, version="v1"):
    v = np.zeros(1024, dtype=np.float32)
    v[i] = 1
    return Representation(version, v, {4+i: 1.0}, v[None, :])


def test_isolated_hnsw_sparse_and_multivector_indexes():
    if not os.environ.get("ESKU_TEST_QDRANT_PORT"):
        pytest.skip("Set the disposable Qdrant test environment")
    with closing(vectors()) as client:
        initial = {c.name for c in client.get_collections().collections}
        entries = {str(i): _vector(i) for i in range(20)}
        with candidate_index(client, entries, "v1") as (rank, indexed):
            assert indexed >= len(entries)
            result = rank(_vector(5), limit=3, ef=64)
            assert all(r[0] == "5" for r in result.values())
            with pytest.raises(ValueError, match="Mixed"):
                rank(_vector(5, "v2"), limit=3, ef=64)
        assert initial == {c.name for c in client.get_collections().collections}


class Probe:
    """Algebraic unit vectors only for storage failure tests."""
    def __init__(self, version):
        self.version = version
        self.executions = []

    def encode(self, texts):
        now = datetime.now(UTC)
        self.executions.append(ModelExecution(
            key="storage-probe", provider="unit-test", model_name="unit-vector",
            model_version="1", configuration_version=self.version, started_at=now, recorded_at=now,
            finished_at=now, outcome=ExecutionOutcome.SUCCEEDED, input_refs=(digest(texts),)))
        return [_vector(i, self.version) for i in range(len(texts))]


def test_checkpoint_loss_of_acknowledgment_replay_and_withdrawal(
        source_database, service_factory, s3, create_bucket, monkeypatch):
    if not os.environ.get("ESKU_PDF_PYTHON"):
        pytest.skip("Set ESKU_PDF_PYTHON")
    with training(source_database, service_factory, s3, create_bucket) as ctx:
        db, reader, store, revision, _ = ctx
        assert RECORD["revision"] == str(revision)
        source = approved_passages(reader, store, revision)
        assert len(source) == 18
        assert graph_candidates(source, ["1.6", "3.6"]) == ["2.3", "1.1"]
        for key, p in source.items():
            entry = RECORD["evidence"][key]
            assert entry["block"] == str(p.block)
            assert entry["lines"] == [dict(page=a.page, line=a.line, box=list(a.box),
                                           statement=str(a.statement.id)) for a in p.anchors]
        for (_, phrase, _), case in zip(ref.QUERIES, RECORD["cases"], strict=True):
            matches = search_pdf(reader, store, revision, phrase)
            assert [p.number for p in matches.passages] == case["literal"]
            assert case["graph"] == graph_candidates(source, case["literal"] + case["dense"][:2])
        with pytest.raises(ValueError, match="versioning"):
            EmbeddingShards(s3, create_bucket())
        bucket = create_bucket(versioned=True)

        def run(engine, **kwargs):
            return list(resume_embeddings(reader, store, revision, EmbeddingShards(s3, bucket),
                                          engine, **kwargs))

        assert not run(Probe("v1"), max_new=0)
        save = s3.put_object

        def lose_ack(**kwargs):
            save(**kwargs)
            raise ConnectionAbortedError("lost reply")

        with monkeypatch.context() as patch:
            patch.setattr(s3, "put_object", lose_ack)
            with pytest.raises(ConnectionAbortedError):
                run(Probe("v1"))
        worker = Probe("v1")
        paused = run(worker, max_new=1)
        assert [(r.count, r.reused) for r, _ in paused] == [(8, True), (8, False)]
        restored = run(worker)
        assert len(worker.executions) == 2
        assert [(r.count, r.reused) for r, _ in restored] == [(8, True), (8, True), (2, False)]
        assert sum(r.count for r, _ in run(worker, max_new=0)) == 18
        assert not run(Probe("v2"), max_new=0)
        assert len(s3.list_object_versions(Bucket=bucket)["Versions"]) == 3
        s3.put_object(Bucket=bucket, Key=restored[0][0].key, Body=b"corrupt")
        with pytest.raises(SourceIntegrityError, match="Damaged"):
            run(worker)
        _, stranger = service_factory(Service.READER)
        monkeypatch.setattr(store, "get", lambda *_: pytest.fail("unapproved read"))
        with pytest.raises(SourceAccessDenied):
            approved_passages(stranger, store, revision)
        assert withdraw_pdf(db, revision)
        with pytest.raises(SourceAccessDenied):
            run(worker)
        assert len(worker.executions) == 2
