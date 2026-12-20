"""Reopen source evidence under a current reader and model grant before using a model."""

from collections import Counter
from dataclasses import dataclass
from uuid import UUID

from core.knowledge_model.entailment import fingerprint
from core.knowledge_model.source import SourceIntegrityError
from core.knowledge_model.structure import PROFILE
from infrastructure.hybrid_search import approved_source, numbered_passages, recheck
from infrastructure.iaea_page_review import page_screen


@dataclass(frozen=True)
class ParagraphView:
    revision: UUID
    original: str
    identity: str
    paragraphs: tuple[str, ...]
    evidence: tuple[dict, ...]


def materialize(reader, originals, revision: UUID, expected: dict[str, str]) -> ParagraphView:
    numbers = tuple(expected)
    if not 2 <= len(numbers) <= 128:
        raise ValueError("Choose between two and 128 unique paragraph numbers")
    source, order = approved_source(reader, originals, revision)
    pool = numbered_passages(source, order)
    indices = {b.id: i for i, b in enumerate(order.blocks)}
    anchors = {a.statement.id: a for a in source.anchors()}
    counts = Counter(b.number for b in order.blocks if b.number)
    original = source.revision.original
    evidence, texts = [], []
    for number in numbers:
        if counts[number] != 1 or number not in pool:
            raise SourceIntegrityError("Missing, held or ambiguous paragraph")
        item = pool[number]
        pages = tuple(dict.fromkeys(a.page for a in item.anchors))
        if page_screen(original, pages) == "hold" or item.anchors[0].paragraph != number:
            raise SourceIntegrityError("Held page or incorrect source position")
        # A new sentence at a line break can start an unnumbered block. Only a
        # previously confirmed complete body hash can authorize that boundary.
        lines = list(item.anchors)
        blocks = [str(item.block)]
        text = item.text
        i = indices[item.block]
        heading = order.blocks[i].heading
        while fingerprint(text) != expected[number]:
            i += 1
            if i >= len(order.blocks) or len(blocks) >= 4:
                raise SourceIntegrityError("Paragraph body differs from the confirmed text")
            block = order.blocks[i]
            tail = [anchors[k] for k in block.statements]
            if (block.kind != "paragraph" or block.number or block.issue or not tail or block.heading != heading
                    or any(a.page != lines[-1].page or a.paragraph for a in tail)):
                raise SourceIntegrityError("Unverified continuation")
            lines.extend(tail)
            blocks.append(str(block.id))
            text += " " + " ".join(source.resolve(a.fragment) for a in tail)
        if not text or len(text) > 4096:
            raise SourceIntegrityError("Empty or overlength paragraph")
        positions = [dict(statement=str(a.statement.id), page=a.page, line=a.line, box=list(a.box),
                          start=a.fragment.start, end=a.fragment.end) for a in lines]
        evidence.append(dict(number=number, blocks=blocks, positions=positions, text_hash=fingerprint(text)))
        texts.append(text)
    identity = fingerprint([PROFILE, str(revision), original.sha256, evidence])
    recheck(reader, revision)
    return ParagraphView(revision, original.sha256, identity, tuple(texts), tuple(evidence))


def run_authorized(reader, originals, revision, expected, infer):
    """Only the text tuple is sent for scoring. Reject the response on any change."""
    before = materialize(reader, originals, revision, expected)
    result = infer(before.paragraphs)
    after = materialize(reader, originals, revision, expected)
    if before != after:
        raise SourceIntegrityError("Changed paragraph evidence")
    return after, result
