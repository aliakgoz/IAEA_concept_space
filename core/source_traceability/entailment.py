"""Conservative review suggestions. A ranking score never enters these functions."""

import re
from decimal import Decimal

from core.knowledge_model.entailment import Assessment, Claim, Relation, Votes
from core.knowledge_model.knowledge import Modality, Proposition
from core.knowledge_model.records import Record
from core.source_traceability.extraction import UnsupportedClause, _parse_clause

POLICY = "scope-review/1"
_LOCATION = re.compile(r"^([Aa]t [a-zA-Z][\w -]*), (.+)$")
_NUMBER = re.compile(r"(?<![\w.])[+-]?[0-9]+(?:\.[0-9]+)?(?![\w.])")
_DURATION = re.compile(r"([\w -]+) for ([0-9]{1,24}(?:\.[0-9]{1,16})?) ([A-Za-z]+)\.?")
_AMBIGUOUS = re.compile(
    r"\b(?:need not|may not|might|cannot|and|or|but|instead|only if|even if|provided|"
    r"except|either|neither|otherwise|however|without|never|despite|notwithstanding)\b", re.I)
_UNSAFE_SUBJECT = re.compile(r"\b(?:after|before|until|while|that|who|whose|it|they|these|those|if|when|during|for|at)\b", re.I)


def clause(text: str) -> Proposition:
    """Reuse the single-clause grammar. Keep an initial location distinct from 'For'."""
    if (not 0 < len(text) <= 2048 or not text.isprintable() or _AMBIGUOUS.search(text)
            or text != " ".join(text.split())
            or (re.search(r"\bnot\b", text, re.I) and not re.search(r"\b(?:must|shall|should) not ", text, re.I))):
        raise UnsupportedClause("Needs review")
    location = _LOCATION.fullmatch(text)
    prop = _parse_clause(location[2] if location else text)
    if _UNSAFE_SUBJECT.search(prop.subject) or prop.predicate.casefold() in {"be", "have", "do"}:
        raise UnsupportedClause("Ambiguous participant or action")
    if location:
        if (prop.scope or any(c.isdigit() for c in location[1])
                or re.search(r"\b(?:not|unless|if|when|during|shall|should|may|must)\b", location[1], re.I)):
            raise UnsupportedClause("Ambiguous location")
        prop = prop.model_copy(update={"scope": location[1]})
    return prop


def _object(text: str | None) -> str:
    # Quantity values, signs, comparators and units are checked separately in order.
    return _NUMBER.sub("#", text or "")


def _differences(a: Proposition, b: Proposition) -> list[str]:
    flags = []
    for field in ("scope", "context", "conditions", "exceptions", "limitations", "subject", "modality"):
        if getattr(a, field) != getattr(b, field):
            flags.append(field)
    if _object(a.object) != _object(b.object):
        flags.append("object")
    if a.quantities != b.quantities:
        flags.append("quantity")
    return flags


class Screen(Record):
    """A search result stays visible for inspection, including any mismatch."""

    differences: tuple[str, ...]
    complete: bool


def screen(query: str, passage: str) -> Screen:
    """Extract explicit constraints without constructing claims from questions."""
    if (type(query) is not str or not query.strip() or len(query) > 256 or not query.isprintable()
            or type(passage) is not str or not passage.strip() or len(passage) > 2048):
        raise ValueError("Use bounded query and evidence")
    unknown = Screen(differences=(), complete=False)
    try:
        source = clause(passage)
    except UnsupportedClause:
        return unknown
    if query.rstrip().endswith("?"):
        return unknown
    try:
        request = clause(query)
    except UnsupportedClause:
        # Retain the noun bound to the duration. A matching number alone is insufficient.
        duration = _DURATION.fullmatch(query)
        issues = []
        if duration:
            obj, value, unit = duration.groups()
            target = re.fullmatch(r"(?:(?:a|the) )?(.+?) for \d+(?:\.\d+)? [A-Za-z]+", source.object or "")
            if not target or target[1] != re.sub(r"^(the|a) ", "", obj):
                issues.append("object")
            if (len(source.quantities) != 1 or source.quantities[0].value != Decimal(value)
                    or source.quantities[0].unit != unit or source.quantities[0].qualifier):
                issues.append("quantity")
        if re.search(r"\beven if\b", query, re.I) and source.exceptions:
            issues.append("exceptions")
        return Screen(differences=tuple(issues), complete=False)
    issues = _differences(source, request)
    if request.negated != source.negated:
        issues.append("polarity")
    if request.predicate != source.predicate:
        issues.append("predicate")
    return Screen(differences=tuple(issues), complete=True)


def model_relation(votes: Votes, minimum: float) -> Relation:
    forward, reverse = votes.forward.peak(minimum), votes.reverse.peak(minimum)
    if forward == reverse == "entailment":
        return "equivalent"
    if forward == reverse == "contradiction":
        return "conflict"
    if (forward, reverse) == ("entailment", "neutral"):
        return "forward"
    if (forward, reverse) == ("neutral", "entailment"):
        return "reverse"
    return "hold"


def assess(left: Claim, right: Claim, votes: Votes, *, profile: str, minimum: float) -> Assessment:
    """Compare two complete anchored assertions. No graph mutations or automatic validation."""
    if (left.digest, right.digest, profile) != (votes.left, votes.right, votes.profile):
        raise ValueError("Mismatched claim, evidence, order or model")
    outcome = model_relation(votes, minimum)
    flags = []
    if left.revision != right.revision:
        flags.append("revision")
    for key, value in left.context.model_dump().items():
        if value is None or value != getattr(right.context, key):
            flags.append(key)
    try:
        a, b = clause(left.text), clause(right.text)
    except UnsupportedClause:
        flags.append("unparsed")
    else:
        flags.extend(_differences(a, b))
        opposite = a.negated != b.negated
        if outcome == "conflict":
            if (not opposite or a.predicate != b.predicate or a.modality != Modality.REQUIREMENT
                    or b.modality != Modality.REQUIREMENT):
                flags.append("conflict_unconfirmed")
        elif opposite:
            flags.append("polarity")
        if a.predicate != b.predicate and (a.negated or b.negated):
            flags.append("negative_predicate")
    if outcome == "hold":
        flags.append("insufficient_model_agreement")
    return Assessment(votes=votes, minimum=minimum, candidate="hold" if flags else outcome,
                      reasons=tuple(flags))
