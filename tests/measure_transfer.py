"""Opt-in retrieval measurement. Test admission, exact source positions and replay."""

import json
import os
from contextlib import closing
from pathlib import Path

from semantic_fixture import training, vectors

from evaluation.hybrid import measure
from evaluation.transfer_reference import QUERIES
from infrastructure.bge import LocalBGE
from infrastructure.semantic_review import Request, reopen, review


def test_transfer(source_database, service_factory, s3, create_bucket):
    model = LocalBGE(Path(os.environ["ESKU_MODEL_ROOT"]), os.environ["ESKU_DEVICE"])
    with training(source_database, service_factory, s3, create_bucket) as ctx:
        _, reader, store, revision, _ = ctx
        with closing(vectors()) as client:
            result = measure(reader, store, revision, client, model, transfer=True)
        for row, (_, query, _) in zip(result["cases"], QUERIES, strict=True):
            receipt, items = review(reader, store, Request(
                revision=revision, query=query, candidates=tuple(row["reranked"])))
            assert reopen(reader, store, receipt) == items
            assert all(item.disposition == "answer_review" for item in items)
    with Path(os.environ["ESKU_RESULT"]).open("x", encoding="utf-8") as fp:
        json.dump(result, fp, indent=2, allow_nan=False)
        fp.write("\n")
    print(result["metrics"])
