"""Private, deterministic page lookup. Never export a positional text stream."""

import re
import unicodedata
from dataclasses import dataclass

from core.knowledge_model.source import SourceIntegrityError


def words(text: str) -> frozenset[str]:
    text = unicodedata.normalize("NFKC", text).casefold().replace("\u00ad", "")
    # Preserve both halves of a hyphenated word and also index a joined line break.
    split = re.findall(r"([a-z]{2,})[-‐]\s*\n\s*([a-z]{2,})", text)
    return frozenset(re.findall(r"\b[a-z]{2,64}\b", text) + [a + b for a, b in split if len(a + b) <= 64])


@dataclass(frozen=True)
class PageTerms:
    confirmed: frozenset[str]
    disputed: frozenset[str]
    readers_with_words: int
    needs_review: bool


def compare_page(docling: str, poppler: str, mupdf: str) -> PageTerms:
    """Each reader has one vote per token per physical page. No cross-page joins."""
    raw = (docling, poppler, mupdf)
    a, b, c = map(words, raw)
    common = (a & b) | (a & c) | (b & c)
    union = a | b | c
    disputed = union - common
    review = (not common or len(disputed) * 10 > len(union)
              or any("\ufffd" in text for text in raw) or not (a and b and c))
    return PageTerms(common, disputed, sum(bool(v) for v in (a, b, c)), review)


def page_index(docling: list[str], poppler: list[str], mupdf: list[str], *, pages: int):
    if pages < 1 or any(len(view) != pages for view in (docling, poppler, mupdf)):
        raise SourceIntegrityError("Page count mismatch between readers")
    postings: dict[str, list[int]] = {}
    review, empty = [], []
    for page, views in enumerate(zip(docling, poppler, mupdf, strict=True), 1):
        result = compare_page(*views)
        for term in sorted(result.confirmed):
            postings.setdefault(term, []).append(page)
        if result.needs_review:
            review.append(page)
        if not result.confirmed:
            empty.append(page)
    return {"postings": postings, "review": review, "empty": empty}
