"""Canonical native PDF text, evidence locations and revision comparisons."""

import re
from collections import Counter, defaultdict, deque
from dataclasses import InitVar, dataclass, field
from typing import Annotated, Iterator, Literal, Self
from uuid import UUID

from pydantic import Field, FiniteFloat, model_validator

from core.knowledge_model.records import Record
from core.knowledge_model.source import (
    PlainTextFragment, SourceIntegrityError, SourceRevision, SourceSection, SourceStatement,
)

# Four point coordinates in the order left, bottom, right, top.
Box = tuple[FiniteFloat, FiniteFloat, FiniteFloat, FiniteFloat]
_NUMBER = re.compile(r"^[ \t]*([0-9]{1,6}(?:\.[0-9]{1,6}){0,6})\.[ \t]+(?=\S)")


class PdfLine(Record):
    text: Annotated[str, Field(min_length=1, max_length=32768)]
    box: Box

    @model_validator(mode="after")
    def check_line(self) -> Self:
        if not self.text.strip() or any(c in self.text for c in "\0\n\r\f"):
            raise ValueError("Expected one visible text line")
        left, bottom, right, top = self.box
        if left >= right or bottom >= top:
            raise ValueError("Expected a positive line area")
        return self


class PdfPage(Record):
    number: Annotated[int, Field(gt=0)]
    crop: Box
    lines: tuple[PdfLine, ...]
    # None means the original parse did not measure bitmap positions.
    images: tuple[Box, ...] | None = Field(default=None, max_length=256)

    @model_validator(mode="after")
    def check_page(self) -> Self:
        x, y, right, top = self.crop
        if x >= right or y >= top:
            raise ValueError("Expected a positive crop area")
        if any(l >= r or b >= t for l, b, r, t in self.images or ()):
            raise ValueError("Expected a positive image area")
        for line in self.lines:
            l, b, r, t = line.box
            if not (x <= l < r <= right and y <= b < t <= top):
                raise ValueError("Text outside the visible page requires review")
        return self


class PdfQuality(Record):
    text_lines: int
    pages_without_text: tuple[int, ...]
    replacement_characters: int


class PdfText(Record):
    parser: str
    version: str
    core_version: str
    ocr: bool
    pages: tuple[PdfPage, ...]

    @model_validator(mode="after")
    def check_pages(self) -> Self:
        if not any(page.lines for page in self.pages):
            raise ValueError("No native text")
        if any(p.number != n for n, p in enumerate(self.pages, 1)):
            raise ValueError("Expected consecutive physical pages")
        return self

    def quality(self) -> PdfQuality:
        return PdfQuality(
            text_lines=sum(len(p.lines) for p in self.pages),
            pages_without_text=tuple(p.number for p in self.pages if not p.lines),
            replacement_characters=sum(
                line.text.count("\ufffd") for p in self.pages for line in p.lines
            ),
        )

    def decoded(self) -> str:
        return "\f".join("\n".join(line.text for line in p.lines) for p in self.pages)


class PdfLayout(Record):
    revision_id: UUID
    citation_id: UUID
    profile: Literal["native-lines/1"] = "native-lines/1"
    text: PdfText
    quality: PdfQuality

    @model_validator(mode="after")
    def check_quality(self) -> Self:
        if self.quality != self.text.quality():
            raise ValueError("Invalid PDF quality measurements")
        return self


@dataclass(frozen=True)
class PdfAnchor:
    page: int
    line: int
    reading_order: int
    paragraph: str | None
    box: Box
    fragment: PlainTextFragment
    statement: SourceStatement


@dataclass(frozen=True)
class PageEvidence:
    section: SourceSection
    span: PlainTextFragment
    anchors: tuple[PdfAnchor, ...]


@dataclass(frozen=True)
class PdfSource:
    """Use offsets in a frozen text layer, never in the PDF byte stream."""

    revision: SourceRevision
    original: InitVar[bytes]
    layout: PdfLayout
    _text: str = field(init=False, repr=False)

    def __post_init__(self, original: bytes) -> None:
        self.revision.original.verify(original)
        if self.revision.media_type != "application/pdf" or self.revision.id != self.layout.revision_id:
            raise SourceIntegrityError("PDF layout refers to a different revision")
        object.__setattr__(self, "_text", self.layout.text.decoded())

    def resolve(self, fragment: PlainTextFragment) -> str:
        if (fragment.revision_id != self.revision.id
                or self._text[fragment.start:fragment.end] != fragment.text):
            raise SourceIntegrityError("The anchor does not match this PDF text layer")
        return fragment.text

    def evidence(self) -> Iterator[PageEvidence]:
        revision_id = self.revision.id
        offset = order = 0
        for page in self.layout.text.pages:
            text = "\n".join(line.text for line in page.lines)
            start = offset
            offset += len(text) + 1  # Form feed between physical pages, including empty ones.
            if not text:
                continue
            span = PlainTextFragment(
                revision_id=revision_id, start=start, end=start + len(text), text=text,
            )
            section = SourceSection(
                revision_id=revision_id, fragment_id=span.id, key=f"pdf-page:{page.number}",
                number=str(page.number), reading_order=page.number - 1,
            )
            anchors = []
            for index, line in enumerate(page.lines, 1):
                # Only a printed numeric prefix on this line is evidence of a paragraph number.
                match = _NUMBER.match(line.text)
                skip = match.end() if match else 0
                fragment = PlainTextFragment(
                    revision_id=revision_id, start=start + skip,
                    end=start + len(line.text), text=line.text[skip:],
                )
                statement = SourceStatement(
                    revision_id=revision_id, section_id=section.id, fragment_id=fragment.id,
                )
                anchors.append(PdfAnchor(
                    page.number, index, order, match[1] if match else None, line.box,
                    fragment, statement,
                ))
                order += 1
                start += len(line.text) + 1
            yield PageEvidence(section, span, tuple(anchors))

    def anchors(self) -> Iterator[PdfAnchor]:
        for page in self.evidence():
            yield from page.anchors

    def locate(self, statement_id: UUID) -> PdfAnchor:
        for anchor in self.anchors():
            if anchor.statement.id == statement_id:
                return anchor
        raise SourceIntegrityError("No matching PDF statement in this revision")


@dataclass(frozen=True)
class LineChange:
    kind: Literal["added", "removed", "changed", "moved", "unchanged"]
    old: PdfAnchor | None
    new: PdfAnchor | None


def compare_lines(before: PdfSource, after: PdfSource) -> Iterator[LineChange]:
    """Match unique paragraph numbers first and repeated exact lines in occurrence order."""
    if before.revision.document_id != after.revision.document_id:
        raise SourceIntegrityError("Cannot compare unrelated documents")
    old, new = list(before.anchors()), list(after.anchors())
    common = Counter(a.paragraph for a in old if a.paragraph)
    counts = Counter(a.paragraph for a in new if a.paragraph)
    unique = {p for p, n in common.items() if n == counts[p] == 1}

    def key(anchor):
        if anchor.paragraph in unique:
            return (anchor.paragraph, None)
        return (anchor.paragraph, anchor.fragment.text)

    available = defaultdict(deque)
    for a in old:
        available[key(a)].append(a)
    used = set()
    for a in new:
        candidates = available[key(a)]
        if not candidates:
            yield LineChange("added", None, a)
            continue
        previous = candidates.popleft()
        used.add(previous.reading_order)
        if previous.fragment.text != a.fragment.text:
            yield LineChange("changed", previous, a)
        elif (previous.page, previous.line, previous.box) != (a.page, a.line, a.box):
            yield LineChange("moved", previous, a)
        else:
            yield LineChange("unchanged", previous, a)
    for a in old:
        if a.reading_order not in used:
            yield LineChange("removed", a, None)
