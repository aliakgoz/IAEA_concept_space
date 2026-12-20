"""Replay a physical page review against exact file identities, without text."""

import hashlib
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field

from core.knowledge_model.source import OriginalContent, SourceIntegrityError
from infrastructure.iaea_files import reviewed_files
from infrastructure.iaea_hierarchy import DIRECTORY, Fixed

PAGES = DIRECTORY / "reviewed-pages.jsonl"
REVIEW_DIGEST = "a97e17c1226253e3064f86b8847cab889171224c827ec483d5cbc68348fd5193"
REGIONS = DIRECTORY / "definition-regions.jsonl"
REGION_DIGEST = "830734c0bae95425b195f11b00cd623b9ca6f4ca71f07fe675d1cb5cabe8e6c6"
Kind = Literal["white", "trace", "print_mark", "crop_mark", "cover", "catalogue", "distribution",
               "series_note", "definition_diagram"]


class PageReview(Fixed):
    code: str
    sha256: str
    kinds: dict[Kind, tuple[int, ...]]
    no_terms: tuple[int, ...]
    replacement: tuple[int, ...]

    @property
    def flagged(self) -> frozenset[int]:
        return frozenset(n for group in self.kinds.values() for n in group)

    def check(self, count: int) -> None:
        flags = self.flagged
        if (sum(map(len, self.kinds.values())) != len(flags)
                or any(not values for values in self.kinds.values())
                or any(n < 1 or n > count for n in flags)
                or not flags.issuperset(self.no_terms + self.replacement)
                or any(tuple(sorted(set(seq))) != seq
                       for seq in (*self.kinds.values(), self.no_terms, self.replacement))):
            raise SourceIntegrityError("Invalid page review")


@lru_cache(maxsize=1)
def _load(path: Path) -> tuple[tuple[OriginalContent, int, PageReview], ...]:
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != REVIEW_DIGEST:
        raise SourceIntegrityError("Unreviewed page classification")
    entries = tuple(PageReview.model_validate_json(line) for line in raw.splitlines())
    files = [row for row in reviewed_files() if row.copy_allowed]
    if len(entries) != len(files):
        raise SourceIntegrityError("Missing file review")
    result = []
    for doc, record in zip(files, entries, strict=True):
        if (record.code, record.sha256) != (doc.code, doc.sha256):
            raise SourceIntegrityError("Wrong file for page review")
        record.check(doc.pages)
        result.append((doc.original, doc.pages, record))
    return tuple(result)


def reviews(path: Path = PAGES) -> tuple[PageReview, ...]:
    # Never expose the cached dictionary to callers.
    return tuple(r.model_copy(deep=True) for _, _, r in _load(path))


class Region(Fixed):
    parent: int | None
    box: tuple[float, float, float, float]
    symbols: str = Field(pattern="^[0-9a-f]{64}$")


class Diagram(Fixed):
    code: str
    sha256: str
    page: int
    printed: int = Field(gt=0)
    scope: Literal["plant_design", "research_facility_design"]
    width: float = Field(gt=0)
    height: float = Field(gt=0)
    regions: tuple[Region, ...]
    state: Literal["hold"]

    def check(self) -> None:
        if tuple(r.parent for r in self.regions) != (None, 0, 0, 1, 1, 2, 2, 6, 6):
            raise SourceIntegrityError("Unexpected definition branches")
        for region in self.regions:
            x, y, right, bottom = region.box
            if not (0 <= x < right <= self.width and 0 <= y < bottom <= self.height):
                raise SourceIntegrityError("Invalid region box")

    def compare_layout(self, dividers: tuple[tuple[float, float, float], ...]) -> tuple[int | None, ...]:
        """Rebuild containment from measured (x, top, bottom) rules in visible PDF points."""
        self.check()
        error = SourceIntegrityError("Inconsistent definition diagram geometry")
        if len(dividers) != 6:
            raise error
        edge = self.regions[0].box[3]
        last = max(r.box[3] for r in self.regions[1:])
        previous = 0.0
        for x, top, bottom in dividers:
            if not (previous < x < self.width and edge < top < last < bottom <= self.height):
                raise error
            previous = x
        if max(b for _, _, b in dividers) - min(b for _, _, b in dividers) > 1:
            raise error

        # Every label must fit in a unique band with both boundaries already visible.
        bands = [(0.0, self.width)]
        for region in self.regions[1:]:
            x, y, right, bottom = region.box
            visible = [v for v, start, _ in dividers if start <= y]
            if any(x <= v <= right and start < bottom for v, start, _ in dividers):
                raise error
            group = [(a, b) for a, b in zip(visible, visible[1:]) if a < x < right < b]
            if len(group) != 1 or group[0] in bands:
                raise error
            bands.append(group[0])

        result = [None]
        for i, (low, high) in enumerate(bands[1:], 1):
            containers = [(b - a, j) for j, (a, b) in enumerate(bands)
                          if j != i and a <= low < high <= b]
            parent = min(containers)[1]
            if self.regions[parent].box[3] >= self.regions[i].box[1]:
                raise error
            result.append(parent)
        if tuple(result) != tuple(r.parent for r in self.regions):
            raise error
        return tuple(result)


def diagrams(path: Path = REGIONS) -> tuple[Diagram, ...]:
    """Return held image references. Line fingerprints preserve extraction errors."""
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != REGION_DIGEST:
        raise SourceIntegrityError("Unreviewed diagram record")
    items = tuple(Diagram.model_validate_json(line) for line in raw.splitlines())
    expected = [(r.code, r.sha256, n) for r in reviews() for n in r.kinds.get("definition_diagram", ())]
    if [(d.code, d.sha256, d.page) for d in items] != expected:
        raise SourceIntegrityError("Definition pages do not match")
    for item in items:
        item.check()
    return items


def page_screen(original: OriginalContent, pages: tuple[int, ...]) -> Literal[
        "unreviewed", "hold", "no_flag"]:
    """Additional quality veto. No result grants access or confirms a proposition."""
    for identity, count, record in _load(PAGES):
        if identity != original:
            continue
        if not pages or any(type(p) is not int or not 1 <= p <= count for p in pages):
            raise SourceIntegrityError("Invalid evidence pages")
        return "hold" if record.flagged.intersection(pages) else "no_flag"
    return "unreviewed"


def main() -> None:
    import json
    from collections import Counter
    records = reviews()
    by_kind = Counter()
    for item in records:
        by_kind.update({label: len(values) for label, values in item.kinds.items()})
    print(json.dumps(dict(files=len(records), flagged=sum(by_kind.values()), kinds=by_kind,
                          no_terms=sum(len(item.no_terms) for item in records),
                          replacement=sum(len(item.replacement) for item in records),
                          diagram_regions=sum(len(d.regions) for d in diagrams()), expert_review=False), indent=2))


if __name__ == "__main__":
    main()
