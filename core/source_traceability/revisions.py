"""Compare logical PDF evidence. Do not infer equivalence from wording or position."""

from collections import Counter
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from core.knowledge_model.knowledge import Evidence, KnowledgeAtom, ModelReference, Origin, Proposition
from core.knowledge_model.pdf import PdfAnchor, PdfSource
from core.knowledge_model.reading import ReadingOrder
from core.knowledge_model.structure import StructuredOrder
from core.knowledge_model.records import Record, record_id
from core.knowledge_model.relations import AtomReference
from core.knowledge_model.source import SourceIntegrityError
from core.source_traceability.extraction import GRAMMAR, UnsupportedClause, _parse_clause

PROFILE = "paragraph-diff/2"
_CONTEXT = ("applicability", "jurisdiction", "authority", "regulatory_status", "publisher",
            "language", "document_series", "title", "authors")
Change = Literal["unchanged", "moved", "reflowed", "changed", "context", "added", "removed", "review"]


class BlockChange(Record):
    kind: Change
    number: str | None
    before: tuple[UUID, ...]
    after: tuple[UUID, ...]
    changed_fields: tuple[str, ...] = ()

    @property
    def retained(self) -> bool:
        return self.kind in ("unchanged", "moved", "reflowed")


class RevisionDelta(Record):
    profile: Literal["paragraph-diff/1", "paragraph-diff/2"] = PROFILE
    previous: UUID
    replacement: UUID
    context_fields: tuple[str, ...]
    changes: tuple[BlockChange, ...]
    proposals: tuple[KnowledgeAtom, ...]
    review: tuple[tuple[UUID, ...], ...]
    previous_pages_without_body: tuple[int, ...]
    replacement_pages_without_body: tuple[int, ...]


class Impact(Record):
    atoms: tuple[AtomReference, ...]
    concepts: tuple[UUID, ...]
    relationships: tuple[UUID, ...]
    inferences: tuple[UUID, ...]


class RevisionReport(Record):
    delta: RevisionDelta
    impact: Impact


@dataclass(frozen=True)
class _Block:
    kind: str
    number: str | None
    context: tuple[str, ...]
    anchors: tuple[PdfAnchor, ...]
    text: str
    region_key: tuple = ()

    @property
    def statements(self) -> tuple[UUID, ...]:
        return tuple(a.statement.id for a in self.anchors)

    @property
    def key(self) -> tuple:
        if self.region_key:
            return self.region_key
        if self.number is not None:
            family = "number" if self.kind in ("paragraph", "review", "item") else self.kind
            return family, self.number
        return (self.kind, self.text)


def _blocks(source: PdfSource, order: ReadingOrder) -> list[_Block]:
    if source.revision.id != order.revision_id:
        raise SourceIntegrityError("Order and revision differ")
    by_id = {a.statement.id: a for a in source.anchors()}
    seen = by_id.copy()
    headings = {}
    notes = {}
    captions = {}
    for b in order.blocks:
        if b.kind == "table":
            captions[b.statements[0]] = b.number
        if b.kind == "footnote":
            notes.setdefault(b.target, []).append(by_id[b.statements[0]].fragment.text)
    blocks = []
    parent = None
    for block in order.blocks:
        lines = tuple(by_id.pop(key) for key in block.statements)
        # Remove only line boundaries. Keep case, signs, punctuation, units and internal spaces.
        text = " ".join(source.resolve(line.fragment).strip() for line in lines)
        context = headings.get(block.heading, ())
        region_key = ()
        if block.kind == "heading":
            headings[block.id] = (*context, f"{block.number or ''} {text}")
        if block.kind == "item":
            context += (parent or "",)
        else:
            parent = text if block.kind == "paragraph" else None
        if cell := getattr(block, "cell", None):
            caption = seen[cell.caption].fragment.text
            label = seen[cell.row_label].fragment.text
            # A unique row label follows a row across page breaks and insertions.
            # Repeated column headings remain separate physical evidence.
            location = label if cell.row else cell.segment
            region_key = (block.kind, captions[cell.caption], location, cell.column)
            context += (caption,)
            if cell.row:
                context += (label, seen[cell.header].fragment.text)
        if block.kind in ("footnote", "continuation"):
            context += (seen[block.target].fragment.text,)
        if block.kind == "figure":
            # The native profile records the box, not pixel identity. Never carry
            # a picture across different originals solely on caption equality.
            context += (source.revision.original.sha256, str(block.image))
        context += tuple(n for k in block.statements for n in notes.get(k, ()))
        blocks.append(_Block(block.kind, block.number, context, lines, text, region_key))
    for kind, ids in (("header", order.headers), ("footer", order.footers)):
        for key in ids:
            line = by_id.pop(key)
            blocks.append(_Block(kind, None, (), (line,), source.resolve(line.fragment)))
    if by_id:
        raise SourceIntegrityError("Missing statements in reading order")
    return blocks


def _classify(old: _Block, new: _Block, context: tuple[str, ...]) -> Change:
    if old.text != new.text:
        return "changed"
    if context or old.context != new.context or old.kind != new.kind:
        return "context"
    if tuple(a.fragment.text for a in old.anchors) != tuple(a.fragment.text for a in new.anchors):
        return "reflowed"
    if any((x.page, x.line, x.box) != (y.page, y.line, y.box)
           for x, y in zip(old.anchors, new.anchors, strict=True)):
        return "moved"
    return "unchanged"


def _parse(source: PdfSource, block: _Block) -> Proposition:
    if block.kind != "paragraph" or (source.revision.language or "").split("-")[0].lower() != "en":
        raise UnsupportedClause("Expected an English paragraph")
    return _parse_clause(block.text)


def _proposal(source: PdfSource, block: _Block) -> KnowledgeAtom:
    name, version = GRAMMAR.split("/")
    key = record_id(PROFILE, *(str(s) for s in block.statements))
    return KnowledgeAtom(
        key=f"revision:{key}", origin=Origin.RULE_EXTRACTED,
        model=ModelReference(name=name, version=version),
        evidence=tuple(Evidence(statement_id=s) for s in block.statements),
        proposition=_parse(source, block), applicability=source.revision.applicability,
        regulatory_status=source.revision.regulatory_status,
    )


def compare_blocks(
    before: PdfSource, previous_order: ReadingOrder, after: PdfSource, replacement_order: ReadingOrder,
) -> RevisionDelta:
    """Use verified reading orders. Emit proposals only for affected replacement blocks."""
    first, last = before.revision, after.revision
    if first.document_id != last.document_id or first.id == last.id:
        raise SourceIntegrityError("Select distinct revisions of one document")
    context = tuple(k for k in _CONTEXT if getattr(first, k) != getattr(last, k))
    if previous_order.profile != replacement_order.profile:
        raise SourceIntegrityError("Compare the same reading profile")
    old = _blocks(before, previous_order)
    new = _blocks(after, replacement_order)
    left, right = Counter(b.key for b in old), Counter(b.key for b in new)
    unique = {b.key: b for b in old if left[b.key] == right[b.key] == 1}
    changes, proposals, review = [], [], []
    for block in new:
        prior = unique.get(block.key)
        if (block.kind == "review" or (prior and prior.kind == "review")
                or left[block.key] > 1 or right[block.key] > 1):
            kind = "review"
        elif prior:
            kind = _classify(prior, block, context)
        else:
            kind = "added"
        change = BlockChange(kind=kind, number=block.number,
                             before=prior.statements if prior else (), after=block.statements)
        changes.append(change)
        if change.retained:
            continue
        if kind == "review" or block.kind != "paragraph":
            review.append(change.after)
            continue
        try:
            proposal = _proposal(after, block)
            proposals.append(proposal)
            if prior and kind == "changed":
                old_clause = _parse(before, prior)
                fields = tuple(k for k in Proposition.model_fields
                               if getattr(old_clause, k) != getattr(proposal.proposition, k))
                changes[-1] = change.model_copy(update={"changed_fields": fields})
        except UnsupportedClause:
            review.append(change.after)
    for block in old:
        if block.key not in unique:
            ambiguous = block.kind == "review" or right[block.key] > 0 or left[block.key] > 1
            changes.append(BlockChange(kind="review" if ambiguous else "removed", number=block.number,
                                       before=block.statements, after=()))
            if ambiguous:
                review.append(block.statements)
    return RevisionDelta(
        profile=PROFILE if isinstance(previous_order, StructuredOrder) else "paragraph-diff/1",
        previous=first.id, replacement=last.id, context_fields=context, changes=tuple(changes),
        proposals=tuple(proposals), review=tuple(review),
        previous_pages_without_body=previous_order.pages_without_body,
        replacement_pages_without_body=replacement_order.pages_without_body,
    )
