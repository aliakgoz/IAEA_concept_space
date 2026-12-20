"""Private, text-free measurement before any GPU or paid dispatch."""

import hashlib
from collections import Counter
from pathlib import Path
from uuid import UUID

from core.knowledge_model.source import SourceIntegrityError, require_english
from core.source_traceability.archive import SourceAccessDenied
from infrastructure.bge import FILES, MAX_TOKENS, RUNTIME, digest
from infrastructure.hybrid_search import approved_source, numbered_passages, recheck
from infrastructure.pdf_batch import _bounded

TOKENIZER = "encoder/tokenizer.json"


class TokenLengths:
    """Compile the exact local tokenizer without loading either model graph."""
    def __init__(self, root: Path):
        import tokenizers

        self.fingerprint = FILES[TOKENIZER]
        raw = (root / TOKENIZER).read_bytes()
        if (tokenizers.__version__ != RUNTIME["tokenizers"]
                or hashlib.sha256(raw).hexdigest() != self.fingerprint):
            raise SourceIntegrityError("Unexpected tokenizer")
        tokenizer = tokenizers.Tokenizer.from_str(raw.decode("utf-8"))
        if tokenizer.padding is not None or tokenizer.truncation is not None:
            raise ValueError("Unexpected tokenizer input policy")
        self.tokenizer = tokenizer.compile()

    def __call__(self, text):
        return len(self.tokenizer.encode(text).ids)


def _measure(reader, originals, revision_id, counter):
    source, order = approved_source(reader, originals, revision_id)
    recheck(reader, revision_id)
    return measure_source(source, order, counter)


def measure_source(source, order, counter):
    """Measure an already verified local input while its reader grant is current."""
    revision = source.revision
    require_english(revision.language)
    revision_id = revision.id
    layout = source.layout
    record = dict(revision=str(revision_id), citation=str(layout.citation_id),
                  publisher=revision.publisher, series=revision.document_series,
                  edition=revision.edition_key, language=revision.language,
                  sha256=revision.original.sha256, bytes=revision.original.byte_count,
                  profile=order.profile, pages=len(layout.text.pages),
                  no_text=list(layout.quality.pages_without_text),
                  no_body=list(order.pages_without_body),
                  replacements=layout.quality.replacement_characters,
                  blocks=dict(Counter(b.kind for b in order.blocks)))
    try:
        passages = numbered_passages(source, order)
    except ValueError:
        return dict(record, state="review_numbering", lengths=None)
    lengths = []
    for p in passages.values():
        length = counter(p.text)
        if type(length) is not int or length < 0:
            raise ValueError("Invalid token count")
        lengths.append({"block": str(p.block), "tokens": length})
    excluded = len(order.blocks) - len(passages)
    blocked = sum(not 2 < item["tokens"] <= MAX_TOKENS for item in lengths)
    state = "review" if (blocked or order.review_count or record["no_text"] or record["no_body"]
                         or record["replacements"]) else "measured"
    return dict(record, state=state, lengths=lengths, paragraphs=len(lengths),
                input_tokens=sum(item["tokens"] for item in lengths), excluded_blocks=excluded,
                outside_profile=blocked)


def prepare(reader, originals, revisions, counter):
    """One bounded plan. Never use a plan or a reviewed file as a future grant."""
    requested = _bounded(revisions)
    if not all(isinstance(key, UUID) for key in requested):
        raise ValueError("Expected revision UUIDs")
    rows = []
    for key in sorted(set(requested)):
        try:
            rows.append(_measure(reader, originals, key, counter))
        except SourceAccessDenied:
            rows.append(dict(revision=str(key), state="withheld"))
    for row in rows:
        if row["state"] != "withheld":
            recheck(reader, UUID(row["revision"]))
    content = dict(format="local-preflight/1", vocabulary_sha256=counter.fingerprint,
                   runtime=RUNTIME["tokenizers"], maximum=MAX_TOKENS, rows=rows,
                   counts=dict(Counter(r["state"] for r in rows)),
                   repeated_requests=len(requested)-len(rows),
                   measured_tokens=sum(r.get("input_tokens", 0) for r in rows),
                   distinct_originals=len({r["sha256"] for r in rows if "sha256" in r}))
    return dict(content, fingerprint=digest(content))
