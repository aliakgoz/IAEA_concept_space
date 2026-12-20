"""Conservative left-to-right reading order derived from an immutable PDF layout."""

import re
from collections import defaultdict
from dataclasses import dataclass
from statistics import median
from uuid import UUID

from core.knowledge_model.pdf import PdfAnchor, PdfSource
from core.knowledge_model.reading import Issue, Kind, ReadingBlock, ReadingOrder

_PAGE = re.compile(r"(?:page\s*)?\d{1,6}(?:\s*(?:of|/)\s*\d{1,6})?", re.I)
_LIST = re.compile(r"^(?:\([A-Za-z0-9]{1,4}\)|[a-zA-Z0-9]{1,3}\)|[-•▪])\s+")
_TERMINAL = (".", "?", "!", ":", ";", "。", "！", "？")
_HYPHEN = ("-", "‐", "\u00ad")


@dataclass(frozen=True)
class _Line:
    anchor: PdfAnchor
    y: float
    height: float
    position: float

    @property
    def x(self) -> float:
        return self.anchor.box[0]

    @property
    def right(self) -> float:
        return self.anchor.box[2]

    @property
    def text(self) -> str:
        return self.anchor.fragment.text.strip()

    @property
    def identity(self) -> UUID:
        return self.anchor.statement.id

    def margin_key(self) -> tuple[str, str] | None:
        if self.position < 0.08:
            edge = "foot"
        elif self.position > 0.92:
            edge = "head"
        else:
            return None
        text = " ".join(self.text.casefold().split())
        if self.anchor.paragraph is None and len(text) <= 100:
            return edge, "#" if _PAGE.fullmatch(text) else text
        return None


def _pages(source: PdfSource):
    pages = [[] for _ in source.layout.text.pages]
    occurrences = defaultdict(set)
    for anchor in source.anchors():
        page = source.layout.text.pages[anchor.page - 1]
        _, low, _, high = page.crop
        _, b, _, t = anchor.box
        y = (t + b) / 2
        line = _Line(anchor, y, t - b, (y - low) / (high - low))
        pages[anchor.page - 1].append(line)
        if (key := line.margin_key()) is not None:
            occurrences[key].add(anchor.page)
    repeated = {k for k, ids in occurrences.items() if len(ids) >= 2}
    return pages, repeated


def _column_groups(lines: list[_Line], height: float) -> list[list[_Line]] | None:
    """Find one clear vertical gutter. Ambiguous rows stay separate for review."""
    if not lines:
        return []
    by_x = sorted(lines, key=lambda line: line.x)
    groups = []
    right = float("-inf")
    for line in by_x:
        if line.x - right > 1.6 * height:
            groups.append([])
        groups[-1].append(line)
        right = max(right, line.right)
    if len(groups) > 2:
        return None
    if len(groups) == 2:
        first, second = groups
        if min(len(first), len(second)) < 2:
            return None
        overlap = min(max(l.y for l in g) for g in groups) - max(min(l.y for l in g) for g in groups)
        if overlap < height:
            return None
        # Short aligned cell grids are more likely a table than flowing paragraphs.
        if all(len(l.text.split()) <= 2 for l in lines):
            return None
    for group in groups:
        group.sort(key=lambda line: (-line.y, line.x, line.anchor.line))
        if any(a.y - b.y < 0.55 * height for a, b in zip(group, group[1:])):
            return None
    return groups


def _classify(line: _Line, height: float) -> tuple[Kind, Issue | None]:
    number = line.anchor.paragraph
    if "\ufffd" in line.text:
        return "review", "replacement-character"
    if line.height >= 1.25 * height and len(line.text) <= 120 and not line.text.endswith(_TERMINAL):
        return "heading", None
    if _LIST.match(line.text):
        return "item", None
    if number and "." not in number:
        return "review", "ambiguous-number"
    return "paragraph", None


def _order(lines: list[_Line], height: float):
    """Split around headings and keep a separate vertical flow per column."""
    sections = []
    group = []
    by_y = sorted(lines, key=lambda line: (-line.y, line.x, line.anchor.line))
    for i, line in enumerate(by_y):
        if _classify(line, height)[0] == "heading":
            if ((i and by_y[i - 1].y - line.y < height)
                    or (i + 1 < len(by_y) and line.y - by_y[i + 1].y < height)):
                # Possible column-local heading or a grid. Never reorder as full-width.
                for entry in lines:
                    yield entry, "review", "ambiguous-layout", False
                return
            sections.append((group, line))
            group = []
        else:
            group.append(line)
    sections.append((group, None))
    for band, heading in sections:
        columns = _column_groups(band, height)
        if columns is None:
            for line in band:
                yield line, "review", "ambiguous-layout", False
        else:
            for column in columns:
                for i, line in enumerate(column):
                    kind, reason = _classify(line, height)
                    yield line, kind, reason, i > 0
        if heading:
            yield heading, "heading", None, False


def _can_continue(prev: _Line, line: _Line, same_column: bool) -> bool:
    if line.anchor.paragraph or not line.text[0].islower():
        return False
    if line.anchor.page == prev.anchor.page + 1:
        return prev.position <= 0.22 and line.position >= 0.78
    h = max(prev.height, line.height)
    return (same_column and line.anchor.page == prev.anchor.page
            and 0.55 * h <= prev.y - line.y <= 1.85 * h and abs(line.x - prev.x) <= 2.5 * h)


def _group_lines(source: PdfSource, arrange, *, keep_margin=None):
    """Share physical evidence and paragraph boundaries between reading profiles."""
    pages, repeated = _pages(source)
    typical = median(line.height for page in pages for line in page)
    headers, footers, empty, blocks = [], [], [], []
    pending: list[_Line] = []

    def emit(lines, kind, issue=None):
        blocks.append((tuple(lines), kind, issue))

    def finish():
        if pending:
            if pending[-1].text.endswith(_HYPHEN):
                emit(pending, "review", "split-word")
            elif not pending[-1].text.endswith(_TERMINAL):
                emit(pending, "review", "incomplete-text")
            else:
                emit(pending, "paragraph")
            pending.clear()

    for page_number, page in enumerate(pages, 1):
        body = []
        for line in page:
            key = line.margin_key()
            if key is None or key not in repeated or (keep_margin and keep_margin(line)):
                body.append(line)
            else:
                (headers if key[0] == "head" else footers).append(line.identity)
        if not body:
            finish()
            empty.append(page_number)
            continue
        for line, kind, issue, same_column in arrange(body, typical):
            if kind != "paragraph":
                finish()
                emit([line], kind, issue)
                continue
            if pending and not pending[-1].text.endswith((*_TERMINAL, *_HYPHEN)):
                if _can_continue(pending[-1], line, same_column):
                    pending.append(line)
                    continue
            finish()
            if line.anchor.paragraph is None and line.text[0].islower():
                emit([line], "review", "uncertain-continuation")
            else:
                pending.append(line)
    finish()
    return blocks, tuple(headers), tuple(footers), tuple(empty)


def build_order(source: PdfSource) -> ReadingOrder:
    """Reproduce the original reading-order/1 profile without changing native evidence."""
    groups, headers, footers, empty = _group_lines(source, _order)
    blocks = []
    heading_id = None
    last_page = 0
    for lines, kind, issue in groups:
        if issue == "ambiguous-layout" or lines[0].anchor.page > last_page + 1:
            heading_id = None
        block = ReadingBlock(
            kind=kind, issue=issue, statements=tuple(l.identity for l in lines),
            heading=None if kind == "heading" else heading_id, number=lines[0].anchor.paragraph,
        )
        blocks.append(block)
        if kind == "heading":
            heading_id = block.id
        last_page = lines[-1].anchor.page
    return ReadingOrder(
        revision_id=source.revision.id, source_profile=source.layout.profile,
        blocks=tuple(blocks), headers=headers, footers=footers, pages_without_body=empty,
    )
