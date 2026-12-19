"""Recompute two distinct review signals from fingerprinted local observations."""

import hashlib
import json
from collections import Counter
from pathlib import Path

from core.source_traceability.support import POLICY, compare
from evaluation import entailment_probe, inference_reference as development
from evaluation import transfer_reference as transfer
from evaluation.transfer_reference import CHALLENGE, MIN_SCORE
from infrastructure.local_nli import PROFILE

BASE = Path(__file__).parent


def decisions(reference, samples):
    rows, total, events = [], 0, set()
    for i, (p, sample) in enumerate(zip(reference.CASES, samples, strict=True), 1):
        left, right = entailment_probe.claims(i, p, version=reference.VERSION)
        previous = entailment_probe.validate_sample(left, right, sample)
        event = sample["execution"]
        if event["key"] in events:
            raise ValueError("Repeated execution key")
        events.add(event["key"])
        total += event["tokens"]["input_tokens"]
        value = compare(left, right, previous.votes, profile=PROFILE, minimum=MIN_SCORE)
        rows.append(dict(id=i, model=value.model, previous=previous.candidate, rule=value.rule,
                         basis=value.basis, agreed=value.assessment.candidate,
                         reasons=list(value.assessment.reasons)))

    # The reference outcome is read only after the evidence and both checks.
    stats = {}
    for signal in ("model", "previous", "rule", "agreed"):
        counts = Counter()
        for row, case in zip(rows, reference.CASES, strict=True):
            result = row[signal]
            counts["correct"] += result == case.expected
            counts["held"] += result == "hold"
            counts["missed"] += result == "hold" and case.expected != "hold"
            counts["wrong_links"] += result != "hold" and result != case.expected
            counts["false_equivalence"] += result == "equivalent" and result != case.expected
            counts["false_conflict"] += result == "conflict" and result != case.expected
            counts["correct_direction"] += result in ("forward", "reverse") and result == case.expected
        stats[signal] = dict(counts)
    return dict(version=reference.VERSION, rows=rows, stats=stats, input_tokens=total)


def grade(samples):
    data = (BASE / "entailment_en_v2.json").read_bytes()
    if hashlib.sha256(data).hexdigest() != "c67610c01f35d08eef5d889a409027fb1c806420d732b63eaa2d5ec8a3fe7fa4":
        raise ValueError("Changed development file")
    prior = json.loads(data)
    if entailment_probe.grade(prior["samples"]) != prior:
        raise ValueError("Missing development observation")
    return dict(policy=POLICY, profile=PROFILE, challenge=CHALLENGE, threshold=MIN_SCORE,
                development_sha256=hashlib.sha256(data).hexdigest(),
                development=decisions(development, prior["samples"]),
                transfer=decisions(transfer, samples), samples=samples)
