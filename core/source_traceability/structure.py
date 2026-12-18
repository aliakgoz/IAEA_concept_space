"""Conservative, native-text-only analysis of numbered sections and labelled regions."""

import re
from collections import defaultdict
from dataclasses import dataclass
from uuid import UUID

from core.knowledge_model.pdf import PdfSource
from core.knowledge_model.structure import Cell, StructuredBlock, StructuredOrder
from core.source_traceability.reading import _Line, _group_lines, _order

_TABLE = re.compile(r"Table\s+(\d{1,6})(?:[.:]\s+(.+)|\s+(\(continued\)))", re.I)
_FIGURE = re.compile(r"(?:Figure|Fig\.)\s+(\d{1,6})[.:]\s+.+", re.I)
_EQUATION = re.compile(r"[^=]{1,64}=[^=]{1,160}\s+\((\d{1,6})\)")
_MARK = re.compile(r"\[([A-Za-z]|\d{1,3})\]")
_NOTE = re.compile(r"\[([A-Za-z]|\d{1,3})\]\s+.+")
_HEADING = re.compile(r"^(\d{1,6}(?:\.\d{1,6}){0,6})\s+\S")
_REFERENCE = re.compile(r"\[(\d{1,4})\]\s+.+")


@dataclass(frozen=True)
class _Grid:
    number: str
    page: int
    caption: UUID
    header: tuple[_Line, ...]
    segment: int
    count: int


def _rows(lines: list[_Line], height: float) -> list[list[_Line]]:
    result = []
    for line in sorted(lines, key=lambda x: (-x.y, x.x, x.anchor.line)):
        if not result or result[-1][0].y - line.y > height * 0.35:
            result.append([])
        result[-1].append(line)
    for row in result:
        row.sort(key=lambda x: x.x)
    return result


def _aligned(row, header, height):
    return (len(row) == len(header)
            and all(abs(l.x - h.x) <= 0.4 * height and not l.anchor.paragraph
                    and "\ufffd" not in l.text and len(l.text) <= 512 for l, h in zip(row, header))
            and all(a.right + height * 0.5 < b.x for a, b in zip(row, row[1:])))


def _grid(caption, match, rows, height, previous):
    """One complete cell per line. Never infer a continuation just from alignment."""
    if len(rows) < 2 or not 2 <= len(rows[0]) <= 16:
        return None
    header = tuple(rows[0])
    labels = tuple(line.text for line in header)
    if (len(set(labels)) != len(labels) or not all(any(c.isalpha() for c in t) for t in labels)
            or not all(_aligned(row, header, height) for row in rows)):
        return None
    number, _, continued = match.groups()
    page = caption.anchor.page
    if continued:
        if (not previous or previous.number != number or previous.page + 1 != page
                or tuple(l.text for l in previous.header) != labels
                or not _aligned(header, previous.header, height)):
            return None
        return _Grid(number, page, previous.caption, header, previous.segment + 1,
                     previous.count + len(rows) - 1)
    return _Grid(number, page, caption.identity, header, 1, len(rows) - 1)


def _table_end(rows, start, height, *, continuation):
    end = start + 1
    while end < len(rows) and len(rows[end]) > 1:
        # A page-top continuation can have extra space above the repeated
        # headers. Still require an exact match to the prior grid in _grid.
        gap = 7 if continuation and end == start + 1 else 4
        if rows[end - 1][0].y - rows[end][0].y > gap * height:
            break
        end += 1
    # A single entry on the next grid baseline may be an incomplete row.
    if end > start + 2 and end < len(rows):
        line = rows[end][0]
        step = rows[end - 2][0].y - rows[end - 1][0].y
        if (not line.anchor.paragraph and not _NOTE.fullmatch(line.text)
                and rows[end - 1][0].y - line.y <= step * 1.25):
            end += 1
    return end


def _figure(line, page, height):
    x0, y0, x1, y1 = page.crop
    left, _, right, top = line.anchor.box
    candidates = [b for b in page.images or ()
                  if x0 <= b[0] < b[2] <= x1 and y0 <= b[1] < b[3] <= y1
                  and 0 <= b[1] - top <= 4 * height and b[0] < right and left < b[2]]
    return candidates[0] if len(candidates) == 1 else None


class _Regions:
    def __init__(self, source: PdfSource):
        self.source = source
        self.grid = None
        self.details = {}

    def region(self, line, kind, issue=None, **details):
        self.details[line.identity] = details
        return line, kind, issue, False

    def table(self, line, match, rows, height, first):
        previous = self.grid if first else None
        grid = self.grid = _grid(line, match, rows, height, previous)
        if not grid:
            yield self.region(line, "review", "uncertain-table")
            for row in rows:
                for cell in row:
                    yield self.region(cell, "review", "uncertain-table")
            return
        if grid.segment > 1:
            yield self.region(line, "continuation", target=grid.caption, number=grid.number)
        else:
            yield self.region(line, "table", number=grid.number)
        for i, row in enumerate(rows):
            for j, entry in enumerate(row):
                cell = Cell(caption=grid.caption, segment=grid.segment,
                            row=grid.count - len(rows) + 1 + i if i else 0, column=j + 1,
                            header=grid.header[j].identity, row_label=row[0].identity)
                yield self.region(entry, "cell" if i else "column", cell=cell)

    def __call__(self, body, height):
        rows = _rows(body, height)
        normal = []
        markers = defaultdict(list)
        for line in body:
            for token in _MARK.finditer(line.text):
                if token.start() > 0:
                    markers[token[1]].append(line)
        i = 0
        while i < len(rows):
            row = rows[i]
            line = row[0]
            text = line.text if len(row) == 1 and "\ufffd" not in line.text else ""
            table = _TABLE.fullmatch(text)
            fig = _FIGURE.fullmatch(text)
            eq = _EQUATION.fullmatch(text)
            note = _NOTE.fullmatch(text) if line.position < 0.23 and line.height < 0.9 * height else None
            if not (table or fig or eq or note):
                normal.extend(row)
                i += 1
                continue
            if normal or fig or eq:
                self.grid = None
            yield from _order(normal, height)
            normal.clear()
            if table:
                end = _table_end(rows, i, height, continuation=bool(table[3]))
                yield from self.table(line, table, rows[i+1:end], height, i == 0)
                i = end
                continue
            if fig:
                image = _figure(line, self.source.layout.text.pages[line.anchor.page - 1], height)
                if image:
                    yield self.region(line, "figure", image=image, number=fig[1])
                else:
                    yield self.region(line, "review", "uncertain-figure")
            elif eq:
                yield self.region(line, "equation", number=eq[1])
            elif note:
                links = markers[note[1]]
                if len(links) == 1 and links[0].y > line.y:
                    yield self.region(line, "footnote", target=links[0].identity, number=note[1])
                else:
                    yield self.region(line, "review", "unresolved-note")
            i += 1
        if normal:
            self.grid = None
        yield from _order(normal, height)


def build_structure(source: PdfSource) -> StructuredOrder:
    """Keep the nearest explicit ancestor. Do not reconstruct missing section levels."""
    regions = _Regions(source)
    # Top-of-page continuation captions and footnotes can repeat at the same edge.
    def keep(line):
        return any(p.fullmatch(line.text) for p in (_TABLE, _FIGURE, _NOTE, _EQUATION))

    groups, headers, footers, empty = _group_lines(source, regions, keep_margin=keep)
    blocks = []
    stack = []
    references = False
    orphan = False
    uncertain = set()
    last_page = 0
    for lines, kind, issue in groups:
        first = lines[0]
        details = regions.details.get(first.identity, {})
        number = first.anchor.paragraph
        if first.anchor.page > last_page + 1 or issue == "ambiguous-layout":
            stack.clear()
            references = False
        last_page = lines[-1].anchor.page
        if kind == "heading":
            if not number and (match := _HEADING.match(first.text)):
                number = match[1]
            parent = number.rpartition(".")[0] if number else ""
            while stack and (not parent or stack[-1].number != parent):
                stack.pop()
            orphan = bool(parent and not stack)
            if orphan:
                kind, issue = "review", "missing-parent"
            references = kind == "heading" and first.text.casefold() in ("references", "bibliography")
        elif orphan and kind in ("paragraph", "item"):
            kind, issue = "review", "missing-parent"
        elif kind == "footnote" and details["target"] in uncertain:
            kind, issue, details = "review", "unresolved-note", {}
        elif references and kind == "paragraph" and (match := _REFERENCE.fullmatch(first.text)):
            kind, number = "reference", match[1]
        block = StructuredBlock(
            kind=kind, issue=issue, statements=tuple(l.identity for l in lines),
            heading=stack[-1].id if stack else None,
            **({"number": number} | details),
        )
        blocks.append(block)
        if kind == "review":
            uncertain.update(block.statements)
        if kind == "heading":
            stack.append(block)
    return StructuredOrder(
        revision_id=source.revision.id, source_profile=source.layout.profile,
        blocks=tuple(blocks), headers=headers, footers=footers, pages_without_body=empty,
    )
