"""Validate a completed neural run, then reveal the independent reference file for grading."""

import hashlib
import json
from pathlib import Path

from core.knowledge_model.execution import ModelExecution
from evaluation.paragraph_source import TEXTS
from infrastructure.bge import MODELS, VERSION, digest
from scripts.paragraph_worker import BATCH, KEYS, LIMIT, POLICY, PROFILES, SOURCE, _validate, top

TARGETS = "3d803b645d04df8f96c047931178db139097ff9a552491138e95fe8289ebbf25"
NAMES = [k.rsplit(".", 1)[1] for k in KEYS]


def validate(result):
    validate_run(result, list(TEXTS.values()), SOURCE, POLICY, LIMIT)


def validate_run(result, texts, source, policy, width):
    n = len(texts)
    if (result["policy"] != policy or result["version"] != digest([VERSION, "cpu"])
            or result["profiles"] != digest(PROFILES) or result["keys"] != KEYS
            or digest(texts) != source or result["texts"] != [digest(t) for t in texts]):
        raise ValueError("Mismatched model, profiles or paragraph order")
    _validate(result["near"], n, n, -1)
    _validate(result["dense"], n, len(KEYS), -1)
    _validate(result["scores"], n, width, 0)
    inputs = [("encoder", texts), ("encoder", PROFILES)]
    for i, row in enumerate(result["near"]):
        if row[i] < 0.99998 or any(x != result["near"][j][i] for j, x in enumerate(row)):
            raise ValueError("Invalid paragraph similarities")
    for i in range(0, n, BATCH):
        pairs = [(PROFILES[j], texts[k]) for k in range(i, min(n, i+BATCH))
                 for j in top(result["dense"][k], width)]
        inputs.append(("ranker", pairs))
    for (kind, values), raw in zip(inputs, result["runs"], strict=True):
        r = ModelExecution.model_validate_json(json.dumps(raw))
        if ((r.model_name, r.model_version) != MODELS[kind] or r.configuration_version != result["version"]
                or r.input_refs != (digest(values),) or len(r.output_refs) != 1
                or r.provider != "local/cpu" or r.outcome.value != "succeeded"):
            raise ValueError("Unexpected model execution")


def evaluate(result):
    validate(result)
    raw = Path(__file__).with_name("paragraph_targets_v1.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != TARGETS:
        raise ValueError("The frozen reference has changed")
    targets = json.loads(raw)
    ids = list(TEXTS)
    if list(targets) != ids:
        raise ValueError("Reference order mismatch")
    rows = []
    for i, number in enumerate(ids):
        short = top(result["dense"][i], LIMIT)
        order = top(result["scores"][i], LIMIT)
        ranked = [NAMES[short[j]] for j in order]
        near = [ids[j] for j in top(result["near"][i], 3, exclude=i)]
        labels = targets[number]
        known = set(labels).intersection(NAMES)
        matching = [k for k in near if set(labels).intersection(targets[k])]
        rows.append(dict(number=number, targets=labels, known=bool(known), ranked=ranked,
                         dense=[NAMES[j] for j in short], near=near, shared=matching))

    inside = [r for r in rows if r["known"]]
    outside = [r for r in rows if not r["known"]]
    multi = [r for r in inside if len(r["targets"]) > 1]
    totals = dict(paragraphs=len(rows), known=len(inside), outside=len(outside), multi=len(multi),
                  links=sum(len(r["targets"]) for r in inside))
    for k in (1, 3, 5):
        for mode in ("dense", "ranked"):
            found = [len(set(r["targets"]).intersection(r[mode][:k])) for r in inside]
            totals[f"{mode}_{k}"] = sum(bool(m) for m in found)
            totals[f"{mode}_links_{k}"] = sum(found)
        totals[f"both_{k}"] = sum(set(r["targets"]).issubset(r["ranked"][:k]) for r in multi)
    for k in (1, 3):
        for group, members in (("near", rows), ("outside_near", outside)):
            totals[f"{group}_{k}"] = sum(bool(set(r["near"][:k]).intersection(r["shared"])) for r in members)
    by_id = {r["number"]: r for r in rows}
    pairs = []
    for r in rows:
        other = r["near"][0]
        if by_id[other]["near"][0] == r["number"] and ids.index(r["number"]) < ids.index(other):
            pairs.append([r["number"], other])
    totals["mutual"] = len(pairs)
    totals["mutual_shared"] = sum(b in by_id[a]["shared"] for a, b in pairs)
    return dict(totals=totals, rows=rows, mutual=pairs, reference=TARGETS,
                result=digest({k: v for k, v in result.items() if k != "runs"}))
