"""Replay unchanged rankings and separately grade a fixed set of declarative pairs."""

import hashlib
import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from core.knowledge_model.entailment import Claim, Context, Votes, fingerprint
from core.knowledge_model.execution import ExecutionOutcome, ModelExecution
from core.knowledge_model.records import record_id
from core.source_traceability.entailment import POLICY, assess, model_relation, screen
from evaluation import inference_reference as ref
from evaluation import semantic_reference as search
from infrastructure.local_nli import MODEL, PROFILE, REVISION

BASE = Path(__file__).parent
RANKINGS = "7ef0fe98458550692c0c14c44cbf9f52e63800f4621d5c4291a698d431320fa7"
CHALLENGE = fingerprint([ref.VERSION, ref.MIN_SCORE, [asdict(c) for c in ref.CASES]])


def replay():
    data = (BASE / "hybrid_en_v2.json").read_bytes()
    if hashlib.sha256(data).hexdigest() != RANKINGS:
        raise ValueError("Reranker record changed")
    old = json.loads(data)
    if old["digest"] != search.DIGEST or old["original"] != search.ORIGINAL.sha256:
        raise ValueError("Previous development set changed")
    paragraphs = {f"{i}.{j}": text for i, (_, page) in enumerate(search.PAGES, 1)
                  for j, text in enumerate(page, 1)}
    rows = []
    for case, (_, query, _) in zip(old["cases"], search.QUERIES, strict=True):
        results = {k: screen(query, paragraphs[k]).model_dump(mode="json") for k in case["reranked"]}
        key = case["reranked"][0]
        rows.append(dict(id=case["id"], first=key, block=old["evidence"][key]["block"], checks=results))

    # Use labels for grading only, after screening.
    def matches(index):
        row = rows[index]
        return not row["checks"][row["first"]]["differences"]

    positive = [i for i, (_, _, target) in enumerate(search.QUERIES) if target]
    negative = [i for i, (_, _, target) in enumerate(search.QUERIES) if not target]
    cutoff = {i for i, c in enumerate(old["cases"]) if c["cutoff"]}
    stats = dict(pairs=sum(len(r["checks"]) for r in rows),
                 positive=sum(matches(i) for i in positive),
                 negative=sum(matches(i) for i in negative),
                 old_positive=len(cutoff.intersection(positive)),
                 old_negative=len(cutoff.intersection(negative)),
                 retained_positive=sum(matches(i) for i in cutoff.intersection(positive)),
                 retained_negative=sum(matches(i) for i in cutoff.intersection(negative)),
                 unresolved=[i + 1 for i in negative if matches(i)])
    return dict(ranking=RANKINGS, revision=old["revision"], stats=stats, rows=rows)


def claims(index, probe, *, version=ref.VERSION):
    context = Context(edition="edition-a", authority="issuer-a", jurisdiction="jurisdiction-a",
                      status="training", applicability="location-a", section="chapter-a", definitions="terms-a")
    alternate = Context(**(context.model_dump() | dict([probe.change]))) if probe.change else context

    def side(text, name, metadata):
        revision = record_id("training-edition", version, metadata.edition)
        anchor = record_id("training-sentence", version, index, name, text)
        return Claim(text=text, revision=revision, statements=(anchor,), context=metadata)

    return side(probe.left, "left", context), side(probe.right, "right", alternate)


def validate_sample(left, right, sample):
    votes = Votes.model_validate_json(json.dumps(sample["votes"]))
    event = ModelExecution.model_validate_json(json.dumps(sample["execution"]))
    if (event.outcome != ExecutionOutcome.SUCCEEDED or (event.model_name, event.model_version) != (MODEL, REVISION)
            or event.configuration_version != PROFILE or event.provider != "local-cpu"
            or event.input_refs != (left.digest, right.digest)
            or event.output_refs != (fingerprint(votes.model_dump()),)
            or not event.cost or event.cost.amount or event.cost.currency != "USD"
            or not event.tokens or not 0 < (event.tokens.input_tokens or 0) <= 1024
            or event.tokens.total_tokens != event.tokens.input_tokens):
        raise ValueError("Incorrect measurement record")
    return assess(left, right, votes, minimum=ref.MIN_SCORE, profile=PROFILE)


def grade(samples):
    rows, counts = [], Counter()
    for index, (probe, sample) in enumerate(zip(ref.CASES, samples, strict=True), 1):
        result = validate_sample(*claims(index, probe), sample)
        raw = model_relation(result.votes, ref.MIN_SCORE)
        rows.append(dict(id=index, raw=raw, candidate=result.candidate, reasons=list(result.reasons)))
        counts["input_tokens"] += sample["execution"]["tokens"]["input_tokens"]
        for stage, predicted in (("raw", raw), ("checked", result.candidate)):
            counts[stage + "_correct"] += predicted == probe.expected
            counts[stage + "_false_equivalence"] += predicted == "equivalent" and predicted != probe.expected
            counts[stage + "_false_conflict"] += predicted == "conflict" and predicted != probe.expected
            counts[stage + "_holds"] += predicted == "hold"
            counts[stage + "_wrong_suggestions"] += predicted != "hold" and predicted != probe.expected
    return dict(version=ref.VERSION, policy=POLICY, profile=PROFILE, challenge=CHALLENGE,
                threshold=ref.MIN_SCORE, retrieval=replay(), samples=samples, rows=rows, stats=dict(counts))
