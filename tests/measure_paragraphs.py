"""Opt-in integration measurement. Run through scripts.measure_paragraph_model."""

import json
import os
import subprocess
from dataclasses import asdict
from pathlib import Path

from core.knowledge_model.entailment import fingerprint
from evaluation import paragraph_source as source
from evaluation.paragraph_evaluation import evaluate
from infrastructure.paragraph_view import run_authorized
from semantic_fixture import training


def infer(texts, *, transfer=False):
    command = [os.environ["ESKU_MODEL_PYTHON"], "-m", "scripts.paragraph_worker",
               "--models", os.environ["ESKU_MODEL_ROOT"], "--checkpoint", os.environ["ESKU_CHECKPOINT"]]
    if transfer:
        command.append("--transfer")
    env = dict(TOKENIZERS_PARALLELISM="false", OMP_NUM_THREADS="4", OPENBLAS_NUM_THREADS="1")
    return json.loads(subprocess.run(command, env=env, input=json.dumps(texts).encode(),
                                     stdout=subprocess.PIPE, timeout=750, check=True).stdout)


def test_measure(source_database, service_factory, s3, create_bucket):
    expected = {k: fingerprint(t) for k, t in source.TEXTS.items()}
    with training(source_database, service_factory, s3, create_bucket, ref=source) as (_, reader, store, rev, _):
        view, result = run_authorized(reader, store, rev, expected, infer)
        assert view.paragraphs == tuple(source.TEXTS.values())
        report = evaluate(result)
        data = dict(source=asdict(view), result=result, report=report)
        with Path(os.environ["ESKU_RESULT"]).open("x") as file:
            json.dump(data, file, default=str, allow_nan=False, separators=(",", ":"))
        print(report["totals"])
