"""Rank original English intents against NROKS concept profiles without opening a publication."""

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

from evaluation.concept_reference import CONCEPTS, LIMIT, QUERIES, REFERENCE
from infrastructure.bge import LocalBGE
from infrastructure.offline_process import deny_network


def describe(topic):
    return f"{topic.name}. {topic.definition} Also called {topic.aliases[0]}."


def rank(model, queries):
    if not 1 <= len(queries) <= 32 or any(not q.isprintable() or not q.isascii()
                                        or not 1 <= len(q.strip()) <= 256 for q in queries):
        raise ValueError("Supply 1 to 32 short, printable English questions")
    profiles = [describe(c) for c in CONCEPTS]
    corpus = model.encode(profiles)
    probes = model.encode(queries)
    if len(corpus) != len(profiles) or len(probes) != len(queries):
        raise ValueError("Incomplete encoder output")
    shortlists = []
    for query in probes:
        scores = [float(np.dot(query.dense, v.dense)) for v in corpus]
        if not all(math.isfinite(s) and abs(s) <= 1.00001 for s in scores):
            raise ValueError("Invalid cosine similarity")
        shortlists.append(sorted(enumerate(scores), key=lambda x: -x[1])[:LIMIT])
    pairs = [(q, profiles[i]) for q, candidates in zip(queries, shortlists, strict=True)
             for i, _ in candidates]
    reranked = model.score(pairs)
    if len(reranked) != len(pairs) or not all(0 <= v <= 1 for v in reranked):
        raise ValueError("Incomplete or non-finite ranking")
    rows = []
    for index, shortlist in enumerate(shortlists):
        rows.append([dict(topic=CONCEPTS[i].key, dense=dense, score=reranked[index * LIMIT + j])
                     for j, (i, dense) in enumerate(shortlist)])
    return rows


def grade(rows):
    targets = {c.key: c for c in CONCEPTS}
    positive = literal = first = dense_first = top_five = negative = false_cutoff = positive_cutoff = 0
    for (phrase, expected), row in zip(QUERIES, rows, strict=True):
        if len(row) != LIMIT or len({v["topic"] for v in row}) != LIMIT:
            raise ValueError("Expected distinct candidates")
        if any(v["topic"] not in targets or not -1.00001 <= v["dense"] <= 1.00001
               or not 0 <= v["score"] <= 1 for v in row):
            raise ValueError("Unknown concept or bad score")
        if row != sorted(row, key=lambda v: -v["dense"]):
            raise ValueError("Wrong retrieval order")
        best = max(row, key=lambda v: v["score"])
        if expected is None:
            negative += 1
            false_cutoff += best["score"] >= 0.5
        else:
            key = "nroks.topic." + expected
            literal += targets[key].name.casefold() in phrase.casefold()
            positive += 1
            first += best["topic"] == key
            dense_first += row[0]["topic"] == key
            top_five += any(v["topic"] == key for v in row)
            positive_cutoff += best["topic"] == key and best["score"] >= 0.5
    return dict(positive=positive, literal_label=literal, dense_first=dense_first, top_five=top_five,
                reranked_first=first, correct_above_half=positive_cutoff, unsupported=negative,
                unsupported_above_half=false_cutoff)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output", type=Path, help="Run the fixed development set")
    mode.add_argument("--question", action="store_true", help="Read one original English question from stdin")
    args = parser.parse_args()
    deny_network()
    model = LocalBGE(args.models, "cpu")
    if args.question:
        rows = rank(model, [sys.stdin.readline(258).rstrip("\n")])
        print(json.dumps(dict(state="candidates_only", topics=sorted(rows[0], key=lambda v: -v["score"]))))
        return
    rows = rank(model, [q for q, _ in QUERIES])
    result = dict(reference=REFERENCE, model=model.version, rows=rows, stats=grade(rows),
                  runs=[v.model_dump(mode="json") for v in model.executions])
    raw = json.dumps(result, separators=(",", ":"), allow_nan=False)
    with args.output.open("x", encoding="utf-8") as out:
        out.write(raw + "\n")
    print(json.dumps(result["stats"]))


if __name__ == "__main__":
    main()
