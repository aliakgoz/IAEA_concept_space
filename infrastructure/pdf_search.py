"""Local literal search of an authorized PDF revision with native evidence."""

from dataclasses import dataclass
from uuid import UUID

from core.knowledge_model.pdf import PdfAnchor
from core.source_traceability.archive import OriginalStore
from infrastructure.pdf_import import read_order
from infrastructure.postgresql.services import ServiceDatabase


@dataclass(frozen=True)
class Passage:
    block_id: UUID
    number: str | None
    heading: PdfAnchor | None
    lines: tuple[PdfAnchor, ...]
    matched_lines: tuple[PdfAnchor, ...]


@dataclass(frozen=True)
class SearchResult:
    revision_id: UUID
    citation_id: UUID
    profile: str
    passages: tuple[Passage, ...]
    more: bool
    excluded_blocks: int
    pages_without_body: tuple[int, ...]


def _key(text: str) -> str:
    return " ".join(text.casefold().split())


def search_pdf(
    database: ServiceDatabase, originals: OriginalStore, revision_id: UUID, phrase: str,
    *, number: str | None = None, limit: int = 20,
) -> SearchResult:
    """Find the first literal occurrence per paragraph or list item. Never join blocks."""
    if (type(phrase) is not str or not 1 <= len(phrase) <= 256 or not phrase.strip()
            or "\x00" in phrase or type(limit) is not int or not 1 <= limit <= 100):
        raise ValueError("Supply a phrase of 1 to 256 characters and a limit of 1 to 100")
    if number is not None and (type(number) is not str or not 1 <= len(number) <= 64):
        raise ValueError("Invalid printed number")
    source, order = read_order(database, originals, revision_id)
    anchors = {a.statement.id: a for a in source.anchors()}
    headings = {b.id: anchors[b.statements[0]] for b in order.blocks if b.kind == "heading"}
    key = _key(phrase)
    matches = []
    more = False
    for block in order.blocks:
        if block.kind not in ("paragraph", "item") or (number is not None and block.number != number):
            continue
        lines = tuple(anchors[s] for s in block.statements)
        terms = [_key(source.resolve(line.fragment)) for line in lines]
        first = " ".join(terms).find(key)
        if first == -1:
            continue
        if len(matches) == limit:
            more = True
            break
        # Normalized positions only select lines. Return exact native fragments and boxes.
        matched = []
        position = 0
        for line, term in zip(lines, terms):
            if position < first + len(key) and position + len(term) > first:
                matched.append(line)
            position += len(term) + 1
        matches.append(Passage(
            block.id, block.number, headings.get(block.heading), lines, tuple(matched),
        ))
    return SearchResult(
        source.revision.id, source.layout.citation_id, order.profile, tuple(matches),
        more, order.review_count, order.pages_without_body,
    )
