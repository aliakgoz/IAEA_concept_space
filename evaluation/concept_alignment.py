"""Evaluate recorded questions in two directions. Targets never enter the scorer."""

from dataclasses import dataclass

from infrastructure.bge import digest
from scripts.measure_concept_alignment import KEYS, POLICY, PROFILES, _matrix, validate


@dataclass(frozen=True)
class Reference:
    question: str
    topic: str
    block: str


def _order(values):
    return sorted(range(len(values)), key=lambda i: (-values[i], KEYS[i]))


def evaluate(result, references):
    """Report one intended topic per question and multiple possible topics per paragraph.

    For reverse retrieval, different questions associated with the same block compete
    for one slot. The best score wins. Scores always have the same input orientation.
    """
    rows = tuple(references)
    expected = validate([r.question for r in rows])
    count = len(rows)
    if (result["policy"] != POLICY or result["profiles"] != digest(PROFILES)
            or result["topics"] != KEYS or result["questions"] != [digest(q) for q in expected]):
        raise ValueError("Mismatched question or vocabulary reference")
    if (any(r.topic not in KEYS or not r.block or not r.block.strip() for r in rows)
            or len({(r.block, r.topic) for r in rows}) != count):
        raise ValueError("Invalid or repeated block and topic")
    dense = _matrix(result["dense"], count, -1.00001, 1.00001)
    cross = _matrix(result["scores"], count, 0, 1)
    targets = {r.question: r for r in rows}
    details = {}
    for q, initial, scores in zip(expected, dense, cross, strict=True):
        target = KEYS.index(targets[q].topic)
        first, final = _order(initial), _order(scores)
        shortlist = sorted(first[:5], key=lambda i: (-scores[i], KEYS[i]))
        details[digest(q)] = {
            "dense_rank": first.index(target)+1, "full_rank": final.index(target)+1,
            "shortlist_rank": shortlist.index(target)+1 if target in shortlist else None,
            "first": KEYS[final[0]], "initial": KEYS[first[0]], "shortlist_first": KEYS[shortlist[0]],
            "top": [KEYS[i] for i in final[:3]],
        }
    stats = {}
    for method in ("dense", "shortlist", "full"):
        ranks = [d[method + "_rank"] for d in details.values()]
        stats[method] = dict(top1=ranks.count(1), top3=sum(r is not None and r <= 3 for r in ranks),
                             top5=sum(r is not None and r <= 5 for r in ranks))
    reverse = {}
    for i, key in enumerate(KEYS):
        positives = {r.block for r in rows if r.topic == key}
        if not positives:
            continue
        ranked = {}
        for method, matrix in (("dense", dense), ("full", cross)):
            best = {}
            for q, scores in zip(expected, matrix, strict=True):
                ref = targets[q].block
                best[ref] = max(best.get(ref, float("-inf")), scores[i])
            blocks = sorted(best, key=lambda b: (-best[b], b))
            ranked[method] = dict(first=blocks[:5], found=len(positives.intersection(blocks[:5])),
                                  ranks={b: j for j, b in enumerate(blocks, 1) if b in positives})
        reverse[key] = ranked
    return dict(questions=details, stats=stats, reverse=reverse, blocks=len({r.block for r in rows}))


def compare(eligible, label_hits, paired_hits, targets):
    """Compare subject locators on identical evidence. Unjudged results stay unjudged."""
    if not targets or not targets <= eligible:
        raise ValueError("Every reference needs eligible evidence")
    if not label_hits <= eligible or not paired_hits <= eligible:
        raise ValueError("Candidate outside the search scope")
    union = label_hits | paired_hits
    return dict(reference=len(targets), label=len(targets & label_hits),
                paired=len(targets & paired_hits), both=len(targets & label_hits & paired_hits),
                added=len((targets & paired_hits) - label_hits), found=len(targets & union),
                missed=len(targets - union), unjudged=len(union - targets))
