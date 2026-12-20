"""Explicit opt-in. This file is outside the automated test pattern."""

import json
import multiprocessing
import os
from contextlib import closing
from pathlib import Path

import numpy as np
from semantic_fixture import training, vectors

from evaluation.hybrid import measure
from infrastructure.bge import LocalBGE
from infrastructure.embedding_checkpoint import EmbeddingShards, resume_embeddings
from infrastructure.object_storage.s3 import S3OriginalStore


def new_worker():
    return LocalBGE(Path(os.environ["ESKU_MODEL_ROOT"]), os.environ["ESKU_DEVICE"])


def stop_after_write(reader, revision, originals, bucket):
    from conftest import _s3_client

    client = _s3_client(*(os.environ["ESKU_TEST_S3_" + name]
                          for name in ("ENDPOINT", "ACCESS_KEY", "SECRET_KEY")))
    save = client.put_object

    def interrupt(**request):
        save(**request)
        os._exit(73)  # Lose the client acknowledgment and all process memory.

    client.put_object = interrupt
    list(resume_embeddings(reader, S3OriginalStore(client, originals), revision,
                           EmbeddingShards(client, bucket), new_worker()))


def test_measure(source_database, service_factory, s3, create_bucket):
    with training(source_database, service_factory, s3, create_bucket) as ctx:
        _, reader, store, revision, original_bucket = ctx
        bucket = create_bucket(versioned=True)
        child = multiprocessing.get_context("spawn").Process(
            target=stop_after_write, args=(reader, revision, original_bucket, bucket))
        child.start()
        child.join(timeout=180)
        if child.is_alive():
            child.kill()
            child.join()
        assert child.exitcode == 73
        model = new_worker()
        segments = list(resume_embeddings(reader, store, revision, EmbeddingShards(s3, bucket), model))
        assert [(r.count, r.reused) for r, _ in segments] == [(8, True), (8, False), (2, False)]
        assert len(model.executions) == 2
        resumed = [v for _, group in segments for v in group.values()]
        from evaluation.semantic_reference import PAGES
        fresh = model.encode([text for _, items in PAGES for text in items])
        for a, b in zip(resumed, fresh, strict=True):
            np.testing.assert_allclose(a.dense, b.dense, atol=1e-5)
            np.testing.assert_allclose(a.tokens, b.tokens, atol=1e-5)
            assert a.sparse.keys() == b.sparse.keys()
            np.testing.assert_allclose([a.sparse[t] for t in b.sparse], list(b.sparse.values()), atol=1e-5)
        assert len(s3.list_object_versions(Bucket=bucket)["Versions"]) == 3
        recovery = dict(worker_exit=child.exitcode, recovered=8, computed_on_resume=10,
                        verified=len(fresh), object_versions=3, atol=1e-5,
                        executions=[e.model_dump(mode="json") for e in model.executions])
        del model
        with closing(vectors()) as client:
            result = measure(reader, store, revision, client, new_worker())
        result["recovery"] = recovery
    with Path(os.environ["ESKU_RESULT"]).open("x", encoding="utf-8") as fp:
        json.dump(result, fp, ensure_ascii=False, indent=2, allow_nan=False)
        fp.write("\n")
    print(result["metrics"])
