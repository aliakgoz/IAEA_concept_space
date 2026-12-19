"""Replay a physical page review against exact file identities, without text."""

import hashlib
from functools import lru_cache
from pathlib import Path
from typing import Literal

from core.knowledge_model.source import OriginalContent, SourceIntegrityError
from infrastructure.iaea_files import reviewed_files
from infrastructure.iaea_hierarchy import DIRECTORY, Fixed

PAGES = DIRECTORY / "reviewed-pages.jsonl"
REVIEW_DIGEST = "d6e938ff5bd08093ce06b25dc1a8a178d3a3d975b5b555963648c4ef0ed88354"
Kind = Literal["white", "trace", "print_mark", "cover", "catalogue", "distribution",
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
                          expert_review=False), indent=2))


if __name__ == "__main__":
    main()
