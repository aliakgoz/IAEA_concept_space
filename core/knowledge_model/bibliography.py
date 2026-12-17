"""Bounded, passive metadata only. A citation carries no source processing rights."""

import json
import re
from typing import Annotated, BinaryIO
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import Field, StringConstraints, field_validator

from core.knowledge_model.records import IdentifiedRecord, record_id
from core.knowledge_model.source import SourceIntegrityError

_Field = Annotated[str, StringConstraints(min_length=1, max_length=512, pattern=r"^\S(?:.*\S)?$")]
_LINE = 8192


class Citation(IdentifiedRecord):
    code: _Field
    title: _Field
    year: Annotated[int, Field(ge=1000, le=9999)]
    isbn: str
    series: _Field
    publisher: _Field
    source_url: Annotated[str, StringConstraints(max_length=2048)]

    @field_validator("isbn")
    @classmethod
    def check_isbn(cls, value: str) -> str:
        if re.fullmatch(r"[0-9]{9}[0-9X]", value):
            digits = [int(n) for n in value[:-1]] + [10 if value[-1] == "X" else int(value[-1])]
            if sum((10 - i) * d for i, d in enumerate(digits)) % 11 == 0:
                return value
        if re.fullmatch(r"97[89][0-9]{10}", value):
            if sum(int(n) * (1 if i % 2 == 0 else 3) for i, n in enumerate(value)) % 10 == 0:
                return value
        raise ValueError("Invalid ISBN or check digit")

    @field_validator("source_url")
    @classmethod
    def check_link(cls, value: str) -> str:
        # Validate as a passive hyperlink. This importer makes no HTTP requests.
        parts = urlsplit(value)
        if (parts.scheme != "https" or not parts.hostname or parts.netloc != parts.hostname
                or not re.fullmatch(r"[a-z0-9.-]+", parts.hostname)
                or any(c.isspace() or c in "\\<>\"'()" for c in value)):
            raise ValueError("Expected an HTTPS publication link without credentials")
        return value

    @field_validator("*", mode="before")
    @classmethod
    def reject_controls(cls, value):
        if isinstance(value, str) and not value.isprintable():
            raise ValueError("Invalid control character")
        return value

    @property
    def id(self) -> UUID:
        # ISBN-10 and the corresponding ISBN-13 identify the same edition.
        body = "978" + self.isbn[:-1] if len(self.isbn) == 10 else self.isbn[:-1]
        return record_id("publication-isbn-v1", body)


def _distinct(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("Duplicate field")
    return dict(pairs)


def read_citations(
    stream: BinaryIO, *, allowed_hosts: frozenset[str], max_rows: int = 1000,
) -> tuple[Citation, ...]:
    """Reject incomplete or ambiguous batches before any writes. The host list is trusted."""
    result = {}
    line = 0
    while raw := stream.readline(_LINE + 1):
        line += 1
        if not isinstance(raw, bytes) or len(raw) > _LINE or line > max_rows:
            raise SourceIntegrityError("Catalogue input exceeds configured limits")
        try:
            record = json.loads(raw.decode("utf-8"), object_pairs_hook=_distinct)
            row = Citation.model_validate(record)
        except (ValueError, RecursionError):
            raise SourceIntegrityError(f"Invalid citation on line {line}") from None
        if urlsplit(row.source_url).hostname not in allowed_hosts:
            raise SourceIntegrityError(f"Unapproved citation host on line {line}")
        if result.setdefault(row.id, row) != row:
            raise SourceIntegrityError(f"Conflicting edition on line {line}")
    if not result:
        raise SourceIntegrityError("Empty citation batch")
    return tuple(result.values())
