"""Versioned reading order references. Original statements keep their native offsets."""

from typing import Literal, Self
from uuid import UUID

from pydantic import Field, model_validator

from core.knowledge_model.records import IdentifiedRecord, Record, record_id

PROFILE = "reading-order/1"
Kind = Literal["heading", "paragraph", "item", "review"]
Issue = Literal[
    "ambiguous-layout", "ambiguous-number", "uncertain-continuation", "split-word",
    "incomplete-text", "replacement-character",
]


class ReadingBlock(IdentifiedRecord):
    kind: Kind
    statements: tuple[UUID, ...] = Field(min_length=1)
    heading: UUID | None = None
    number: str | None = None
    issue: Issue | None = None

    @model_validator(mode="after")
    def check(self) -> Self:
        if (self.issue is not None) != (self.kind == "review"):
            raise ValueError("A review block needs one reason")
        if self.kind == "heading" and self.heading is not None:
            raise ValueError("A heading cannot reference another heading in this profile")
        return self

    @property
    def id(self) -> UUID:
        return record_id("pdf-block", PROFILE, self.kind, *(str(s) for s in self.statements))


class ReadingOrder(Record):
    revision_id: UUID
    source_profile: Literal["native-lines/1"]
    profile: Literal["reading-order/1"] = PROFILE
    blocks: tuple[ReadingBlock, ...]
    headers: tuple[UUID, ...]
    footers: tuple[UUID, ...]
    pages_without_body: tuple[int, ...]

    @model_validator(mode="after")
    def check(self) -> Self:
        if tuple(sorted(set(self.pages_without_body))) != self.pages_without_body or any(
            n < 1 for n in self.pages_without_body
        ):
            raise ValueError("Expected ordered physical page numbers")
        seen = set()
        headings = set()
        for block in self.blocks:
            if block.heading is not None and block.heading not in headings:
                raise ValueError("Missing or forward heading reference")
            if block.kind == "heading":
                headings.add(block.id)
            for statement in block.statements:
                if statement in seen:
                    raise ValueError("Repeated statement in reading order")
                seen.add(statement)
        for statement in (*self.headers, *self.footers):
            if statement in seen:
                raise ValueError("Duplicate or reused margin statement")
            seen.add(statement)
        return self

    @property
    def review_count(self) -> int:
        return sum(b.kind == "review" for b in self.blocks)
