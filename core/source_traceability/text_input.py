"""Bound untrusted input before it reaches the plain-text archive."""

from collections.abc import Sequence
from typing import BinaryIO

from pydantic import PositiveInt

from core.knowledge_model.records import Record
from core.knowledge_model.source import (
    require_english,
    Permission, PlainTextFragment, SourceDocument, SourceIntegrityError, SourceRevision,
)
from core.source_traceability.archive import SourceAccessDenied, SourceArchive


class TextLimits(Record):
    max_bytes: PositiveInt = 4 * 1024 * 1024
    max_ranges: PositiveInt = 4096
    max_captured_characters: PositiveInt = 8 * 1024 * 1024


def import_plain_text(
    archive: SourceArchive,
    document: SourceDocument,
    revision: SourceRevision,
    stream: BinaryIO,
    ranges: Sequence[tuple[int, int]] = (),
    *,
    limits: TextLimits = TextLimits(),
) -> tuple[PlainTextFragment, ...]:
    """The caller supplies trusted metadata and ranges. Only the stream is untrusted."""
    require_english(revision.language)
    if revision.rights.collection is not Permission.ALLOWED:
        raise SourceAccessDenied("Collection permission is required")
    size = revision.original.byte_count
    if revision.media_type != "text/plain" or revision.document_id != document.id:
        raise SourceIntegrityError("Expected a plain-text revision for the selected document")
    if not 0 < size <= limits.max_bytes or len(ranges) > limits.max_ranges:
        raise SourceIntegrityError("Text import exceeds configured limits or is empty")
    captured = 0
    for start, end in ranges:
        if type(start) is not int or type(end) is not int or not 0 <= start < end <= size:
            raise SourceIntegrityError("Invalid text range")
        captured += end - start
        if captured > limits.max_captured_characters:
            raise SourceIntegrityError("Text ranges exceed the configured capture limit")

    data = bytearray()
    while len(data) <= size:
        chunk = stream.read(min(65536, size + 1 - len(data)))
        if not isinstance(chunk, bytes):
            raise SourceIntegrityError("Expected a binary input stream")
        if not chunk:
            break
        data.extend(chunk)
    if len(data) != size:
        raise SourceIntegrityError("Unexpected source length")
    # No interpretation of links, templates, role names, commands or model input.
    try:
        return archive.register_text_source(document, revision, bytes(data), ranges)
    except UnicodeDecodeError:
        raise SourceIntegrityError("The source is not valid UTF-8") from None
