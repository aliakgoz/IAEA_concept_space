"""Local literal search of an authorized PDF revision with native evidence."""

import re
import unicodedata
from dataclasses import dataclass
from uuid import UUID

from core.knowledge_model.source import require_english
from core.knowledge_model.pdf import Box, PdfAnchor
from core.knowledge_model.reading import PROFILE as LEGACY
from core.knowledge_model.structure import PROFILE, Cell, StructuredOrder
from core.source_traceability.archive import OriginalStore
from infrastructure.pdf_import import _checked_order
from infrastructure.pdf_revisions import RevisionHistory, _history
from infrastructure.postgresql.services import Service, ServiceDatabase


@dataclass(frozen=True)
class Passage:
    block_id: UUID
    number: str | None
    heading: PdfAnchor | None
    lines: tuple[PdfAnchor, ...]
    matched_lines: tuple[PdfAnchor, ...]
    kind: str
    sections: tuple[PdfAnchor, ...]
    cell: Cell | None = None
    caption: PdfAnchor | None = None
    column_header: PdfAnchor | None = None
    row_label: PdfAnchor | None = None
    image: Box | None = None
    target: PdfAnchor | None = None
    notes: tuple[PdfAnchor, ...] = ()


@dataclass(frozen=True)
class SearchResult:
    revision_id: UUID
    citation_id: UUID
    profile: str
    passages: tuple[Passage, ...]
    more: bool
    excluded_blocks: int
    pages_without_body: tuple[int, ...]
    history: RevisionHistory


def _key(text: str) -> str:
    return " ".join(text.casefold().split())


_LEFT_NUMBER = re.compile(r"(?:\d|[+−-]|\d[.,/e])$")
_RIGHT_NUMBER = re.compile(r"(?:\d|[.,/]\d|e[+−-]?\d)")


def _word_char(c: str) -> bool:
    return c.isalnum() or c == "_" or unicodedata.category(c).startswith("M")


def _position(text: str, key: str, numeric_boundaries: bool, *, whole_words: bool = False) -> int:
    """Reject partial digits, common decimal and exponent boundaries, and lost signs."""
    start = text.find(key)
    while start >= 0:
        end = start + len(key)
        numeric_left = numeric_boundaries and key[0].isdecimal() and _LEFT_NUMBER.search(text[max(0, start - 2):start])
        numeric_right = numeric_boundaries and key[-1].isdecimal() and _RIGHT_NUMBER.match(text, end)
        left = whole_words and key[0].isalnum() and start > 0 and _word_char(text[start - 1])
        right = whole_words and key[-1].isalnum() and end < len(text) and _word_char(text[end])
        if not (numeric_left or numeric_right or left or right):
            return start
        start = text.find(key, start + 1)
    return start


def search_pdf(
    database: ServiceDatabase, originals: OriginalStore, revision_id: UUID, phrase: str,
    *, language: str = "en", number: str | None = None, limit: int = 20, include_superseded: bool = False,
    numeric_boundaries: bool = True, whole_words: bool = False, profile: str = PROFILE,
    kinds: tuple[str, ...] = ("paragraph", "item"),
) -> SearchResult:
    """Select regions explicitly. Do not concatenate cells, captions or footnotes."""
    require_english(language)
    allowed = {"paragraph", "item", "heading"}
    if profile == PROFILE:
        allowed.update(("table", "column", "cell", "footnote", "figure", "equation", "reference"))
    if (profile not in (LEGACY, PROFILE) or type(kinds) is not tuple or not kinds
            or not all(isinstance(k, str) and k in allowed for k in kinds)):
        raise ValueError("Invalid reading profile or search region")
    if (type(phrase) is not str or not 1 <= len(phrase) <= 256 or not phrase.strip()
            or "\x00" in phrase or type(limit) is not int or not 1 <= limit <= 100):
        raise ValueError("Supply a phrase of 1 to 256 characters and a limit of 1 to 100")
    if number is not None and (type(number) is not str or not 1 <= len(number) <= 64):
        raise ValueError("Invalid printed number")
    if any(type(option) is not bool for option in (include_superseded, numeric_boundaries, whole_words)):
        raise ValueError("Use Boolean search options")
    with database.connect(Service.READER) as db:
        row = db.execute(
            """SELECT p.revision::text, p.layout::text, p.reading::text, h.*
               FROM esku.reader_pdf_order(%s, %s) p CROSS JOIN esku.reader_pdf_history(%s) h""",
            (revision_id, profile, revision_id),
        ).fetchone()
    history = _history(row[3:] if row else None)
    source, order = _checked_order(row, originals, revision_id, profile)
    if history.state == "superseded" and not include_superseded:
        return SearchResult(revision_id, source.layout.citation_id, order.profile, (), False,
                            len(order.blocks), order.pages_without_body, history)
    anchors = {a.statement.id: a for a in source.anchors()}
    headings = {b.id: anchors[b.statements[0]] for b in order.blocks if b.kind == "heading"}
    paths = order.paths() if isinstance(order, StructuredOrder) else {}
    notes = {}
    for b in order.blocks:
        if b.kind == "footnote":
            notes.setdefault(b.target, []).append(anchors[b.statements[0]])
    key = _key(phrase)
    matches = []
    more = False
    for block in order.blocks:
        if block.kind not in kinds or (number is not None and block.number != number):
            continue
        lines = tuple(anchors[s] for s in block.statements)
        terms = [_key(source.resolve(line.fragment)) for line in lines]
        first = _position(" ".join(terms), key, numeric_boundaries, whole_words=whole_words)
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
        cell = getattr(block, "cell", None)
        family = paths.get(block.id, (block.heading,) if block.heading else ())
        matches.append(Passage(
            block.id, block.number, headings.get(block.heading), lines, tuple(matched), block.kind,
            tuple(headings[k] for k in family), cell,
            anchors[cell.caption] if cell else None, anchors[cell.header] if cell else None,
            anchors[cell.row_label] if cell else None, getattr(block, "image", None),
            anchors.get(getattr(block, "target", None)),
            tuple(n for key_id in block.statements for n in notes.get(key_id, ())),
        ))
    return SearchResult(
        source.revision.id, source.layout.citation_id, order.profile, tuple(matches),
        more, order.review_count, order.pages_without_body, history,
    )
