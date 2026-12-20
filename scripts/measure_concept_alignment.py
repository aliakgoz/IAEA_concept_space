"""Score original English review questions against profiles, with no source or expected labels."""

import argparse
import json
import math
import os
import tempfile
from pathlib import Path

import numpy as np

from core.knowledge_model.execution import ModelExecution
from infrastructure.bge import LocalBGE, digest
from infrastructure.offline_process import deny_network
from scripts.measure_concept_search import CONCEPTS, describe

POLICY = "question-alignment/1"
BATCH = 8
KEYS = [c.key for c in CONCEPTS]
PROFILES = [describe(c) for c in CONCEPTS]


def validate(questions):
    if (type(questions) is not list or not 1 <= len(questions) <= 128
            or any(type(q) is not str or not q.isascii() or not q.isprintable()
                   or not q.endswith("?") or q != q.strip() or not 4 <= len(q) <= 256
                   for q in questions) or len(set(questions)) != len(questions)):
        raise ValueError("Supply 1 to 128 distinct original English questions")
    return sorted(questions, key=digest)


def _matrix(rows, height, low, high):
    if (type(rows) is not list or len(rows) != height
            or any(type(row) is not list or len(row) != len(KEYS) for row in rows)
            or any(type(n) is not float or not math.isfinite(n) or not low <= n <= high
                   for row in rows for n in row)):
        raise ValueError("Incomplete or invalid score matrix")
    return rows


def _checkpoint(path, version, key, inputs, evaluate, check, *, policy=POLICY):
    """One immutable local checkpoint per step. Reject changed or incomplete results."""
    identity = digest([policy, version, KEYS, key, [digest(part) for part in inputs]])
    saved = path / (key + ".json")
    cached = saved.exists()
    if cached:
        record = json.loads(saved.read_bytes())
    else:
        matrix, runs = evaluate()
        record = dict(identity=identity, matrix=matrix, runs=runs)
        record["digest"] = digest(record)
    if (set(record) != {"identity", "matrix", "runs", "digest"} or record["identity"] != identity
            or record["digest"] != digest({k: v for k, v in record.items() if k != "digest"})):
        raise ValueError("Checkpoint identity or digest mismatch")
    check(record["matrix"])
    for raw, part in zip(record["runs"], inputs, strict=True):
        run = ModelExecution.model_validate_json(json.dumps(raw))
        if (run.configuration_version != version or run.input_refs != (digest(part),)
                or run.provider != "local/cpu" or run.outcome.value != "succeeded"):
            raise ValueError("Unexpected model receipt")
    if not cached:
        temp = None
        try:
            with tempfile.NamedTemporaryFile(dir=path, mode="w", delete=False) as stream:
                temp = Path(stream.name)
                json.dump(record, stream, separators=(",", ":"), allow_nan=False)
                stream.flush()
                os.fsync(stream.fileno())
            os.link(temp, saved)
            directory = os.open(path, os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            if temp:
                temp.unlink(missing_ok=True)
    return record


def score(model, questions, folder):
    """Full matrix only for a small evaluation. A new question set requires a different folder."""
    queries = validate(questions)
    folder.mkdir(mode=0o700, exist_ok=True)
    version = model.version

    def encode():
        start = len(model.executions)
        profiles = model.encode(PROFILES)
        probes = model.encode(queries)
        matrix = [[float(np.dot(q.dense, t.dense)) for t in profiles] for q in probes]
        return matrix, [v.model_dump(mode="json") for v in model.executions[start:]]

    base = _checkpoint(folder, version, "dense", [PROFILES, queries], encode,
                       lambda x: _matrix(x, len(queries), -1.00001, 1.00001))
    output = []
    runs = list(base["runs"])
    for i in range(0, len(queries), BATCH):
        chunk = queries[i:i+BATCH]
        pairs = [(q, p) for q in chunk for p in PROFILES]

        def compare():
            start = len(model.executions)
            values = model.score(pairs)
            rows = [values[j:j + len(KEYS)] for j in range(0, len(values), len(KEYS))]
            return rows, [v.model_dump(mode="json") for v in model.executions[start:]]

        part = _checkpoint(folder, version, f"pairs-{i:03}", [pairs], compare,
                           lambda x: _matrix(x, len(chunk), 0, 1))
        runs.extend(part["runs"])
        output.extend(part["matrix"])
    return dict(policy=POLICY, version=version, profiles=digest(PROFILES), topics=KEYS,
                questions=[digest(q) for q in queries], dense=base["matrix"], scores=output, runs=runs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--questions", type=Path, required=True,
                        help="JSON array of original English NROKS questions only")
    parser.add_argument("--checkpoint", type=Path, required=True)
    args = parser.parse_args()
    deny_network()
    if args.questions.stat().st_size > 65536:
        raise ValueError("Oversize question file")
    queries = validate(json.loads(args.questions.read_bytes()))
    model = LocalBGE(args.models, "cpu")
    result = score(model, queries, args.checkpoint)
    print(json.dumps(dict(questions=len(queries), comparisons=len(queries)*len(KEYS),
                          new_calls=len(model.executions), result=digest(result))))


if __name__ == "__main__":
    main()
