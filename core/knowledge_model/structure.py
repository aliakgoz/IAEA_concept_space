"""Logical PDF regions. Each link points back to an original native statement."""

from typing import Literal, Self
from uuid import UUID

from pydantic import Field, model_validator

from core.knowledge_model.pdf import Box
from core.knowledge_model.reading import Issue, Kind, ReadingBlock, ReadingOrder
from core.knowledge_model.records import Record, record_id

PROFILE = "reading-order/2"
Region = Literal["table", "continuation", "column", "cell", "footnote",
                 "figure", "equation", "reference"]
Reason = Literal["uncertain-table", "unresolved-note", "uncertain-figure", "missing-parent"]


class Cell(Record):
    caption: UUID
    segment: int = Field(ge=1)
    row: int = Field(ge=0)
    column: int = Field(ge=1)
    header: UUID
    row_label: UUID


class StructuredBlock(ReadingBlock):
    kind: Kind | Region
    issue: Issue | Reason | None = None
    cell: Cell | None = None
    image: Box | None = None
    target: UUID | None = None

    @model_validator(mode="after")
    def check(self) -> Self:
        if (self.issue is not None) != (self.kind == "review"):
            raise ValueError("A review block needs one reason")
        if (self.kind in ("cell", "column")) != (self.cell is not None):
            raise ValueError("Expected table coordinates only on cells")
        if self.cell and ((self.kind == "column") != (self.cell.row == 0)):
            raise ValueError("Column headings occupy row zero")
        if (self.kind == "figure") != (self.image is not None):
            raise ValueError("Expected a measured figure")
        if (self.kind in ("footnote", "continuation")) != (self.target is not None):
            raise ValueError("Expected a note or continuation target")
        return self

    @property
    def id(self) -> UUID:
        return record_id("pdf-block", PROFILE, self.kind, *(str(s) for s in self.statements))


class StructuredOrder(ReadingOrder):
    profile: Literal["reading-order/2"] = PROFILE
    blocks: tuple[StructuredBlock, ...]

    @model_validator(mode="after")
    def check_links(self) -> Self:
        seen = {}
        positions = set()
        for block in self.blocks:
            if block.target and block.target not in seen:
                raise ValueError("Missing or forward reference")
            if block.kind == "continuation" and seen[block.target].kind != "table":
                raise ValueError("Missing initial table caption")
            for key in block.statements:
                seen[key] = block
            if c := block.cell:
                header = seen.get(c.header)
                label = seen.get(c.row_label)
                if (c.caption not in seen or seen[c.caption].kind != "table"
                        or not header or not header.cell or header.kind != "column"
                        or not label or not label.cell or label.cell.column != 1
                        or (header.cell.caption, header.cell.segment, header.cell.column)
                        != (c.caption, c.segment, c.column)
                        or (label.cell.caption, label.cell.segment, label.cell.row)
                        != (c.caption, c.segment, c.row)):
                    raise ValueError("Cell refers outside its table, segment, row or column")
                position = (c.caption, c.segment, c.row, c.column)
                if position in positions:
                    raise ValueError("Duplicate table coordinate")
                positions.add(position)
        return self

    def paths(self) -> dict[UUID, tuple[UUID, ...]]:
        """Ancestor block IDs in root-first order. A heading excludes itself."""
        paths = {}
        for b in self.blocks:
            paths[b.id] = paths[b.heading] + (b.heading,) if b.heading else ()
        return paths
