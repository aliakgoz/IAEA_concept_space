"""Offline model worker. Accept only the two frozen NROKS paragraph sets."""

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

from infrastructure.bge import LocalBGE, digest
from infrastructure.offline_process import deny_network
from scripts.measure_concept_alignment import KEYS, PROFILES, _checkpoint

POLICY = "paragraph-ranking/1"
SOURCE = "e804c1579e3e04fb8b2725c8c7232618fd0f173554384abf26472ca985b65bc1"
TRANSFER = "dfb484f5bd589570b1017c6429df9033f8e1dc414f69b8a34e91c1a44b4461d5"
TRANSFER_POLICY = "cross-document/1"
BATCH = 8
LIMIT = 5


def _validate(matrix, rows, cols, lower):
    if (type(matrix) is not list or len(matrix) != rows
            or any(type(r) is not list or len(r) != cols for r in matrix)
            or any(type(x) is not float or not math.isfinite(x) or not lower <= x <= 1
                   for r in matrix for x in r)):
        raise ValueError("Invalid neural scores")


def top(row, n, *, exclude=None):
    return sorted((i for i in range(len(row)) if i != exclude), key=lambda i: (-row[i], i))[:n]


def score(model, texts, folder, *, transfer=False):
    policy = TRANSFER_POLICY if transfer else POLICY
    width = 1 if transfer else LIMIT
    if digest(texts) != (TRANSFER if transfer else SOURCE):
        raise ValueError("Unexpected paragraph batch")
    folder.mkdir(mode=0o700, exist_ok=True)
    count = len(texts)

    def encode():
        start = len(model.executions)
        bodies = model.encode(texts)

        # No concept or reference labels participate in the paragraph similarity calculation.
        def similarities(others):
            return [[float(np.clip(np.dot(a.dense, b.dense), -1, 1)) for b in others] for a in bodies]

        near = similarities(bodies)
        dense = similarities(model.encode(PROFILES))
        return [a + b for a, b in zip(near, dense, strict=True)], [
            v.model_dump(mode="json") for v in model.executions[start:]]

    base = _checkpoint(folder, model.version, "embeddings", [texts, PROFILES], encode,
                       lambda m: _validate(m, count, count + len(KEYS), -1), policy=policy)
    near = [r[:count] for r in base["matrix"]]
    dense = [r[count:] for r in base["matrix"]]
    runs = list(base["runs"])
    scores = []
    for i in range(0, count, BATCH):
        chunk = dense[i:i+BATCH]
        pairs = [(PROFILES[j], texts[i+k]) for k, row in enumerate(chunk) for j in top(row, width)]

        def compare():
            start = len(model.executions)
            values = model.score(pairs)
            return [values[j:j+width] for j in range(0, len(values), width)], [
                v.model_dump(mode="json") for v in model.executions[start:]]

        part = _checkpoint(folder, model.version, f"pairs-{i:03}", [pairs], compare,
                           lambda m: _validate(m, len(chunk), width, 0), policy=policy)
        scores.extend(part["matrix"])
        runs.extend(part["runs"])
    return dict(policy=policy, version=model.version, profiles=digest(PROFILES), keys=KEYS,
                texts=[digest(t) for t in texts], dense=dense, near=near, scores=scores, runs=runs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--transfer", action="store_true")
    args = parser.parse_args()
    deny_network()
    texts = json.loads(sys.stdin.buffer.read(65536))
    if digest(texts) != (TRANSFER if args.transfer else SOURCE):
        raise ValueError("Unexpected paragraph batch")
    result = score(LocalBGE(args.models, "cpu"), texts, args.checkpoint, transfer=args.transfer)
    json.dump(result, sys.stdout, allow_nan=False, separators=(",", ":"))


if __name__ == "__main__":
    main()
