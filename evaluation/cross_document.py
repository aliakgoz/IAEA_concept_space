"""Fit on the first NROKS experiment. Score a different set before revealing its labels."""

import hashlib
import json
from pathlib import Path

import numpy as np

from evaluation.cross_document_source import BODIES
from evaluation.paragraph_evaluation import NAMES, evaluate, validate_run
from infrastructure.bge import digest
from scripts.paragraph_worker import TRANSFER, TRANSFER_POLICY, top

CALIBRATION = "b1a3de0e9464eb66c514e9c4c713ad0d30d02c84e8741f73d3ec8de766840965"
REFERENCE = "c53e79645dce0e4cadaaaecf1f2bf7246c888f6f74c8cb10b0ebd5ac140f183b"


def frozen(file, expected):
    raw = Path(__file__).with_name(file).read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("Changed frozen evaluation file")
    return json.loads(raw)


def features(result):
    # Both runs score the first encoder choice in column zero.
    rows = []
    for profile, scores in zip(result["dense"], result["scores"], strict=True):
        a, b = top(profile, 2)
        p = min(1 - 1e-12, max(1e-12, scores[0]))
        rows.append([profile[a], profile[a] - profile[b], np.log(p / (1-p))])
    return np.array(rows, dtype=np.float64)


def fit():
    """Class-balanced logistic regression with a unit L2 penalty on standardized slopes."""
    previous = frozen("paragraph_model_en_v1.json", CALIBRATION)
    report = evaluate(previous)
    y = np.array([r["dense"][0] in r["targets"] for r in report["rows"]], dtype=float)
    x = features(previous)
    mean, scale = x.mean(0), x.std(0)
    x = np.column_stack([np.ones(len(y)), (x-mean)/scale])
    weight = np.where(y == 1, 0.5/y.mean(), 0.5/(1-y.mean()))
    beta = np.zeros(4)
    penalty = np.diag([0, 1, 1, 1])
    for _ in range(40):
        p = 1/(1 + np.exp(-np.clip(x @ beta, -40, 40)))
        gradient = x.T @ (weight * (p-y)) + penalty @ beta
        if np.linalg.norm(gradient) < 1e-10:
            return mean, scale, beta
        curvature = x.T @ ((weight * p * (1-p))[:, None] * x) + penalty
        beta -= np.linalg.solve(curvature, gradient)
    raise ValueError("Failed to fit the review model")


def neighbours(matrix, documents):
    """Use no profiles or reference topics. A link needs reciprocal first choices across two PDFs."""
    n = len(documents)
    docs = set(documents)
    if len(docs) < 2 or len(matrix) != n:
        raise ValueError("At least two publications are required")
    order, best = [], []
    for i, doc in enumerate(documents):
        ranked = [j for j in top(matrix[i], n) if documents[j] != doc]
        order.append(ranked[:3])
        best.append({next(j for j in ranked if documents[j] == d) for d in docs if d != doc})
    graph = [sorted(j for j in choices if i in best[j]) for i, choices in enumerate(best)]
    groups, seen = [], set()
    for seed in range(n):
        if seed in seen or not graph[seed]:
            continue
        component, todo = set(), [seed]
        while todo:
            i = todo.pop()
            if i not in component:
                component.add(i)
                todo.extend(graph[i])
        groups.append(sorted(component))
        seen.update(component)
    return order, graph, groups


def predict(result):
    """Withhold a suggestion at negative fitted log odds. No automatic approval."""
    validate_run(result, list(BODIES.values()), TRANSFER, TRANSFER_POLICY, 1)
    ids = list(BODIES)
    order, graph, groups = neighbours(result["near"], [k.split("/")[0] for k in ids])
    mean, scale, beta = fit()
    values = (features(result)-mean)/scale @ beta[1:] + beta[0]
    if not np.all(np.isfinite(values)):
        raise ValueError("Non-finite review score")
    rows = []
    for i, key in enumerate(ids):
        choices = top(result["dense"][i], 3)
        rows.append(dict(key=key, topics=[NAMES[j] for j in choices],
                         neighbours=[ids[j] for j in order[i]], reciprocal=[ids[j] for j in graph[i]],
                         route="review" if values[i] >= 0 else "withhold", margin=round(float(values[i]), 8)))
    return dict(rows=rows, groups=[[ids[j] for j in group] for group in groups],
                fit=dict(mean=mean.tolist(), scale=scale.tolist(), weights=beta.tolist()),
                result=digest({k: v for k, v in result.items() if k != "runs"}))


def grade(result):
    output = predict(result)
    labels = frozen("cross_document_judgments_v1.json", REFERENCE)
    if list(labels) != list(BODIES):
        raise ValueError("Reference order mismatch")
    rows = output["rows"]
    for row in rows:
        target = labels[row["key"]]
        row.update(target=target, known=target in NAMES, correct=row["topics"][0] == target,
                   hits=[k for k in row["neighbours"] if labels[k] == target])
    known = [r for r in rows if r["known"]]
    outside = [r for r in rows if not r["known"]]
    sent = [r for r in rows if r["route"] == "review"]
    withheld = {r["key"] for r in rows if r["route"] == "withhold"}
    novel = [{i for i in labels if labels[i] == t} for t in set(labels.values()) - set(NAMES)]
    groups = [set(g) for g in output["groups"]]
    output["stats"] = dict(
        total=len(rows), known=len(known), outside=len(outside), first=sum(r["correct"] for r in known),
        three=sum(r["target"] in r["topics"] for r in known), proposed=len(sent),
        correct_proposed=sum(r["correct"] for r in sent),
        held_correct=sum(r["correct"] and r["key"] in withheld for r in known),
        held_outside=sum(r["key"] in withheld for r in outside),
        held_known=sum(r["key"] in withheld for r in known),
        closest=sum(r["neighbours"][0] in r["hits"] for r in rows),
        closest_three=sum(bool(r["hits"]) for r in rows),
        outside_closest=sum(r["neighbours"][0] in r["hits"] for r in outside),
        components=len(groups), singletons=len(rows)-sum(map(len, groups)),
        homogeneous=sum(len({labels[k] for k in g}) == 1 for g in groups),
        outside_subjects=len(novel), recovered=sum(g in groups for g in novel),
        recovered_and_held=sum(g in groups and g <= withheld for g in novel))
    return output


def recorded():
    """Restore the symmetric matrix from the stored upper triangle, including the diagonal."""
    records = Path(__file__).with_name("cross_document_scores_v1.json")
    result = json.loads(records.read_bytes())
    upper = json.loads(records.with_name("cross_document_similarities_v1.json").read_bytes())
    n = len(BODIES)
    if [len(row) for row in upper] != list(range(n, 0, -1)):
        raise ValueError("Incomplete matrix")
    result["near"] = [[upper[min(i, j)][abs(i-j)] for j in range(n)] for i in range(n)]
    return result


if __name__ == "__main__":
    print(json.dumps(grade(recorded())["stats"], indent=2))
