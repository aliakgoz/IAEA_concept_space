"""Screen a bounded, ordered candidate list against current, verified PDF evidence."""

import re
from dataclasses import dataclass
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StringConstraints

from core.knowledge_model.entailment import Claim, Digest, Votes, fingerprint
from core.knowledge_model.pdf import PdfAnchor
from core.knowledge_model.records import Record
from core.knowledge_model.source import SourceIntegrityError
from core.source_traceability.entailment import POLICY, Screen, screen
from core.source_traceability.support import Review, compare
from infrastructure.hybrid_search import approved_source, numbered_passages, recheck
from infrastructure.iaea_page_review import page_screen

REVIEW_POLICY = POLICY + "/questions-1"
_INTERROGATIVE = re.compile(r"^(who|what|which|when|where|why|how|is|are|do|does|did|can|may|must|should|shall)\b", re.I)


def is_question(text: str) -> bool:
    return "?" in text or bool(_INTERROGATIVE.match(text.strip()))


Number = Annotated[str, StringConstraints(min_length=1, max_length=64, pattern=r"^[0-9]+(?:\.[0-9]+)*$")]


class Request(Record):
    language: Literal["en"] = "en"
    revision: UUID
    query: str = Field(min_length=1, max_length=256)
    candidates: tuple[Number, ...] = Field(min_length=1, max_length=5)


class Receipt(Record):
    request: Request
    policy: str
    digest: Digest


@dataclass(frozen=True)
class Item:
    number: str
    block: UUID
    lines: tuple[PdfAnchor, ...]
    headings: tuple[PdfAnchor, ...]
    notes: tuple[PdfAnchor, ...]
    check: Screen | None
    hold: str | None
    question: bool

    @property
    def disposition(self) -> str:
        """Distinguish unanswered questions from complete assertions. No approval state."""
        if self.hold:
            return self.hold
        if self.question:
            return "answer_review"
        if self.check and self.check.differences:
            return "mismatch_review"
        return "clause_review" if self.check and self.check.complete else "fragment_review"


def _references(lines):
    return [(str(a.statement.id), a.page, a.line, list(a.box), fingerprint(a.fragment.text)) for a in lines]


def review(reader, originals, request: Request) -> tuple[Receipt, tuple[Item, ...]]:
    """Return every requested item. A score or a clear screen cannot create a claim."""
    if (request.language != "en" or not request.query.isprintable() or not request.query.strip()
            or len(set(request.candidates)) != len(request.candidates)):
        raise ValueError("Invalid phrase or duplicate candidate")
    source, order = approved_source(reader, originals, request.revision)
    passages = numbered_passages(source, order)
    if not set(request.candidates) <= passages.keys():
        raise SourceIntegrityError("Missing or unreviewable paragraph")
    anchors = {a.statement.id: a for a in source.anchors()}
    paths = order.paths()
    headings = {b.id: b.statements for b in order.blocks if b.kind == "heading"}
    notes = {}
    for block in order.blocks:
        if block.kind == "footnote":
            notes.setdefault(block.target, []).extend(block.statements)
    rows, evidence = [], []
    for k in request.candidates:
        p = passages[k]
        before = tuple(anchors[s] for h in paths[p.block] for s in headings[h])
        after = tuple(anchors[s] for a in p.anchors for s in notes.get(a.statement.id, ()))
        pages = tuple(a.page for a in before + p.anchors + after)
        quality = page_screen(source.revision.original, pages)
        hold = None
        if quality == "hold":
            hold = "page_review"
        elif after:
            hold = "note_review"
        elif len(p.text) > 2048:
            hold = "overlength"
        check = None if hold else screen(request.query, p.text)
        item = Item(k, p.block, p.anchors, before, after, check, hold, is_question(request.query))
        rows.append(item)
        evidence.append([k, str(p.block), _references(before), _references(p.anchors), _references(after),
                         quality, hold, item.disposition, None if check is None else check.model_dump(mode="json")])
    stamp = fingerprint([REVIEW_POLICY, request.model_dump(mode="json"), source.revision.model_dump(mode="json"),
                         order.profile, evidence])
    recheck(reader, request.revision)
    return Receipt(request=request, policy=REVIEW_POLICY, digest=stamp), tuple(rows)


def reopen(reader, originals, receipt: Receipt) -> tuple[Item, ...]:
    """Rebuild the exact selection under current grants. Store receipts privately."""
    new, rows = review(reader, originals, receipt.request)
    if new != receipt:
        raise SourceIntegrityError("Changed context, evidence, controls or review request")
    return rows


def compare_evidence(reader, originals, receipt: Receipt, left: Claim, right: Claim, votes: Votes,
                     *, profile: str, minimum: float) -> Review:
    """Recheck two selected assertions against authorized lines before releasing a suggestion.

    The controller supplies reviewed scope and model provenance. Both assertions must
    correspond to complete retrieved paragraphs. A query can never supply a premise.
    """
    items = reopen(reader, originals, receipt)
    index = {tuple(a.statement.id for a in item.lines): item for item in items}
    if left.statements == right.statements:
        raise SourceIntegrityError("Select two different passages")
    sections = []
    for claim in (left, right):
        item = index.get(claim.statements)
        if (not item or item.hold or claim.revision != receipt.request.revision
                or claim.text != " ".join(a.fragment.text for a in item.lines)):
            raise SourceIntegrityError("Unmatched or held evidence")
        sections.append(tuple(a.statement.id for a in item.headings))
    if sections[0] != sections[1]:
        raise SourceIntegrityError("Different heading paths require review")
    comparison = compare(left, right, votes, profile=profile, minimum=minimum)
    recheck(reader, receipt.request.revision)
    return comparison
