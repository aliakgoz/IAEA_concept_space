"""Opt-in tokenizer probe on the same permitted development PDF. Run with disposable services."""

import json
import os
from pathlib import Path

from semantic_fixture import training

from infrastructure.workload import TokenLengths, prepare


def test_measure_workload(source_database, service_factory, s3, create_bucket):
    length = TokenLengths(Path(os.environ["ESKU_MODEL_ROOT"]))
    with training(source_database, service_factory, s3, create_bucket) as ctx:
        _, reader, originals, revision, _ = ctx
        report = prepare(reader, originals, [revision], length)
        assert report == prepare(reader, originals, [revision], length)
        assert report["counts"] == {"measured": 1}
        assert report["rows"][0]["paragraphs"] == 18
        assert report["rows"][0]["outside_profile"] == 0
    with Path(os.environ["ESKU_RESULT"]).open("x", encoding="utf-8") as output:
        json.dump(report, output, indent=2, allow_nan=False)
        output.write("\n")
