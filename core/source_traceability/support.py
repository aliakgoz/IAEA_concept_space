"""Compare controlled English obligations for review. No automatic graph writes."""

import re
from typing import Literal

from core.knowledge_model.entailment import Assessment, Claim, Relation, Votes
from core.knowledge_model.knowledge import Modality, Proposition
from core.knowledge_model.records import Record
from core.source_traceability.entailment import _differences, clause, model_relation
from core.source_traceability.extraction import UnsupportedClause

POLICY = "english-support/1"

# Only unambiguous transitive verb forms in this small controlled grammar.
_PARTICIPLES = {
    "approved": "approve", "archived": "archive", "checked": "check", "closed": "close",
    "filed": "file", "inspected": "inspect", "issued": "issue", "labeled": "label",
    "labelled": "label", "locked": "lock", "marked": "mark", "opened": "open",
    "photographed": "photograph", "recorded": "record", "removed": "remove",
    "retained": "retain", "reviewed": "review", "sealed": "seal", "signed": "sign",
    "tested": "test", "verified": "verify", "written": "write",
}
_NOUN = r"the [a-z]+(?: [a-z]+)?"
_PASSIVE = re.compile(
    rf"(?P<patient>[Tt]he [a-z]+(?: [a-z]+)?) (?P<modal>shall|must|may|should) "
    rf"(?P<negative>not )?be (?P<verb>[a-z]+) by (?P<agent>{_NOUN})\.?"
)
_CONDITION = re.compile(r"If (?:it [a-z]+|the [a-z]+ is [a-z]+)")
_DURATION = re.compile(
    r"(?P<frame>the [a-z]+(?: [a-z]+)? for )?"
    r"(?P<op>at least|at most|more than|less than|exactly) "
    r"[0-9]{1,24}(?:\.[0-9]{1,16})? (?:seconds|minutes|hours|days|weeks)"
)
_REPEATED = re.compile(rf"(?P<item>{_NOUN}) (?:daily|weekly|monthly|yearly)")


class Review(Record):
    """Keep a rule hint separate from a suggestion supported by both checks."""

    policy: Literal["english-support/1"] = POLICY
    model: Relation
    rule: Relation
    basis: str
    assessment: Assessment


def _parse(text: str) -> tuple[Proposition, bool]:
    prefix, comma, main = text.rpartition(", ")
    match = _PASSIVE.fullmatch(main)
    if match:
        verb = _PARTICIPLES.get(match["verb"])
        if not verb:
            raise UnsupportedClause("Unreviewed passive verb")
        # The rewrite is local to the comparison. Votes refer to the original text.
        main = (f"{match['agent']} {match['modal']} {match['negative'] or ''}"
                f"{verb} {match['patient'].lower()}.")
        text = prefix + comma + main
    prop = clause(text)
    subject = prop.subject
    if subject.startswith("The "):
        subject = "the " + subject[4:]
    elif subject == "Staff":
        subject = "staff"  # The controlled common noun. Keep named actors and units case-sensitive.
    return prop.model_copy(update={"subject": subject}), bool(match)


def _duration_implies(a: Proposition, b: Proposition) -> bool:
    """Strict subset for one explicit duration. No unit conversion or float rounding."""
    if len(a.quantities) != 1 or len(b.quantities) != 1:
        return False
    x, y = a.quantities[0], b.quantities[0]
    left, right = _DURATION.fullmatch(a.object or ""), _DURATION.fullmatch(b.object or "")
    if (not left or not right or left["frame"] != right["frame"] or x.unit != y.unit
            or a.predicate != ("retain" if left["frame"] else "wait")):
        return False
    u, v = left["op"], right["op"]
    if u == "exactly":
        return {"more than": x.value > y.value, "at least": x.value >= y.value,
                "less than": x.value < y.value, "at most": x.value <= y.value}.get(v, False)
    lower, upper = {"at least", "more than"}, {"at most", "less than"}
    if u in lower and v in lower:
        return x.value > y.value or (x.value == y.value and u == "more than" and v == "at least")
    if u in upper and v in upper:
        return x.value < y.value or (x.value == y.value and u == "less than" and v == "at most")
    return False


def _stronger(a: Proposition, b: Proposition, changes: set[str]) -> str | None:
    # A single restriction can change. Do not combine inference steps.
    if a.negated or b.negated or a.exceptions or a.modality != Modality.REQUIREMENT:
        return None
    if (changes == {"conditions"} and not a.conditions and len(b.conditions) == 1
            and _CONDITION.fullmatch(b.conditions[0].text)):
        return "conditional_duty"
    if changes == {"object"} and a.predicate == "inspect":
        match = _REPEATED.fullmatch(a.object or "")
        if match and match["item"] == b.object:
            return "frequency"
    if changes <= {"quantity", "object"} and _duration_implies(a, b):
        return "duration"
    return None


def _rule(left: Claim, right: Claim) -> tuple[Relation, str]:
    if left.revision != right.revision:
        return "hold", "revision"
    for field, value in left.context.model_dump().items():
        if value is None or value != getattr(right.context, field):
            return "hold", field
    try:
        a, first = _parse(left.text)
        b, second = _parse(right.text)
    except UnsupportedClause:
        return "hold", "unparsed"
    if a.predicate != b.predicate:
        return "hold", "predicate"
    changes = set(_differences(a, b))
    if not changes:
        if a.negated != b.negated:
            if a.modality != Modality.REQUIREMENT:
                return "hold", "polarity"
            return "conflict", "opposite_duty"
        return "equivalent", "explicit_agent" if first or second else "same_clause"
    for direction, x, y in (("forward", a, b), ("reverse", b, a)):
        reason = _stronger(x, y, changes)
        if reason:
            return direction, reason
    return "hold", "+".join(sorted(changes))


def compare(left: Claim, right: Claim, votes: Votes, *, profile: str, minimum: float) -> Review:
    """Use the ordered votes only after checking their binding. Preserve disagreement."""
    if (left.digest, right.digest, profile) != (votes.left, votes.right, votes.profile):
        raise ValueError("Mismatched claim, evidence, order or model")
    raw = model_relation(votes, minimum)
    rule, basis = _rule(left, right)
    reasons = ()
    if rule == "hold":
        reasons = (basis,)
    elif raw != rule:
        reasons = ("model_uncertain" if raw == "hold" else "model_disagrees",)
    checked = Assessment(votes=votes, minimum=minimum,
                         candidate="hold" if reasons else rule, reasons=reasons)
    return Review(model=raw, rule=rule, basis=basis, assessment=checked)
