"""Unicode evidence in versioned text layers from local structured documents."""

from dataclasses import InitVar, dataclass, field
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import Field, model_validator

from core.knowledge_model.records import Record
from core.knowledge_model.source import (
    PlainTextFragment, SourceIntegrityError, SourceRevision, SourceSection, SourceStatement,
)

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
FORMATS = {"text/html": "html", "application/xml": "xml", DOCX: "docx"}


class Element(Record):
    path: tuple[Annotated[int, Field(gt=0)], ...] = Field(min_length=1, max_length=64)
    kind: Literal["heading", "paragraph", "item", "column", "cell", "caption", "footnote", "reference"]
    level: int = Field(ge=0, le=9)
    text: str = Field(min_length=1, max_length=65536)

    @model_validator(mode="after")
    def check(self) -> Self:
        if (self.kind == "heading") != bool(self.level) or not self.text.strip() or "\x00" in self.text:
            raise ValueError("Invalid element")
        return self


class MarkupLayout(Record):
    profile: Literal["element-text/1"] = "element-text/1"
    revision_id: UUID
    format: Literal["docx", "html", "xml"]
    engine: str = Field(min_length=1, max_length=128)
    blocks: tuple[Element, ...] = Field(min_length=1, max_length=4096)
    omitted_subtrees: int = Field(ge=0)
    ocr: Literal[False] = False

    @model_validator(mode="after")
    def check(self) -> Self:
        paths = [b.path for b in self.blocks]
        if sorted(set(paths)) != paths:
            raise ValueError("Expected unique elements in source order")
        return self


@dataclass(frozen=True)
class MarkupAnchor:
    order: int
    part: str | None
    element: Element
    fragment: PlainTextFragment
    statement: SourceStatement
    ancestors: tuple[UUID, ...]


@dataclass(frozen=True)
class MarkupSource:
    revision: SourceRevision
    original: InitVar[bytes]
    layout: MarkupLayout
    anchors: tuple[MarkupAnchor, ...] = field(init=False)
    sections: tuple[tuple[SourceSection, PlainTextFragment], ...] = field(init=False)
    _text: str = field(init=False, repr=False)

    def __post_init__(self, original: bytes) -> None:
        self.revision.original.verify(original)
        rid = self.revision.id
        if self.layout.revision_id != rid or FORMATS.get(self.revision.media_type) != self.layout.format:
            raise SourceIntegrityError("Document layout mismatch")
        part = "word/document.xml" if self.layout.format == "docx" else None
        blocks = self.layout.blocks
        text = "\n".join(b.text for b in blocks)
        object.__setattr__(self, "_text", text)
        fragments = []
        start = 0
        for b in blocks:
            fragments.append(PlainTextFragment(
                revision_id=rid, start=start, end=start + len(b.text), text=b.text,
            ))
            start += len(b.text) + 1

        # Each section ends before the next heading of equal or higher rank.
        ends, open_levels = {}, []
        for i, b in enumerate(blocks):
            if b.level:
                while open_levels and blocks[open_levels[-1]].level >= b.level:
                    ends[open_levels.pop()] = i - 1
                open_levels.append(i)
        sections, anchors, stack = [], [], []
        for i, (b, fragment) in enumerate(zip(blocks, fragments, strict=True)):
            if b.level:
                while stack and stack[-1][0] >= b.level:
                    stack.pop()
                end = fragments[ends.get(i, len(blocks)-1)].end
                span = PlainTextFragment(revision_id=rid, start=fragment.start, end=end,
                                         text=text[fragment.start:end])
                section = SourceSection(
                    revision_id=rid, fragment_id=span.id, reading_order=i, heading=b.text,
                    key="element-text/1:" + ".".join(map(str, b.path)),
                    parent_id=stack[-1][1] if stack else None,
                )
                sections.append((section, span))
                stack.append((b.level, section.id))
            statement = SourceStatement(revision_id=rid, fragment_id=fragment.id,
                                        section_id=stack[-1][1] if stack else None)
            parents = stack[:-1] if b.level else stack
            anchors.append(MarkupAnchor(i, part, b, fragment, statement, tuple(k for _, k in parents)))
        object.__setattr__(self, "anchors", tuple(anchors))
        object.__setattr__(self, "sections", tuple(sections))

    def locate(self, statement_id: UUID) -> MarkupAnchor:
        for a in self.anchors:
            if a.statement.id == statement_id:
                return a
        raise SourceIntegrityError("This statement belongs to a different document or revision")

    def resolve(self, fragment: PlainTextFragment) -> str:
        if (fragment.revision_id != self.revision.id
                or self._text[fragment.start:fragment.end] != fragment.text):
            raise SourceIntegrityError("The element does not match this document")
        return fragment.text
