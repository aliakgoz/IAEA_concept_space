"""Immutable source records and UTF-8 text anchors."""

import json
from dataclasses import InitVar, dataclass, field
from datetime import date
from enum import StrEnum
from hashlib import sha256
from typing import Annotated, Self
from uuid import UUID, uuid5

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

# Permanent namespace for ESKU source identifiers.
_SOURCE_NAMESPACE = UUID("45848e70-9152-4a5f-8224-f337096aca36")
_Key = Annotated[str, StringConstraints(min_length=1, max_length=512, pattern=r"^\S(?:.*\S)?$")]
_Label = Annotated[str, StringConstraints(pattern=r"\S")]
_Sha256 = Annotated[str, StringConstraints(min_length=64, max_length=64, pattern=r"^[a-f0-9]+$")]
_Offset = Annotated[int, Field(ge=0)]


def _source_id(kind: str, *key: str | int) -> UUID:
    name = json.dumps([kind, *key], separators=(",", ":"), ensure_ascii=True)
    return uuid5(_SOURCE_NAMESPACE, name)


class SourceIntegrityError(ValueError):
    """Source bytes or text do not match the canonical record."""


class _Record(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")


class Permission(StrEnum):
    UNKNOWN = "unknown"
    ALLOWED = "allowed"
    PROHIBITED = "prohibited"


class SourceRights(_Record):
    collection: Permission = Permission.UNKNOWN
    ai_processing: Permission = Permission.UNKNOWN
    redistribution: Permission = Permission.UNKNOWN
    basis: _Label | None = None


class SourceDocument(_Record):
    """A publisher-qualified key that stays the same across revisions."""

    key: _Key

    @property
    def id(self) -> UUID:
        return _source_id("document", self.key)


class OriginalContent(_Record):
    sha256: _Sha256
    byte_count: _Offset

    @classmethod
    def from_bytes(cls, original: bytes) -> Self:
        return cls(sha256=sha256(original).hexdigest(), byte_count=len(original))

    @property
    def object_key(self) -> str:
        return f"sha256/{self.sha256}"

    def verify(self, original: bytes) -> None:
        if self != OriginalContent.from_bytes(original):
            raise SourceIntegrityError("Original bytes do not match the revision fingerprint")


class SourceRevision(_Record):
    document_id: UUID
    edition_key: _Key
    original: OriginalContent
    title: _Label
    media_type: _Label
    source_url: _Label | None = None
    authors: tuple[_Label, ...] = ()
    publisher: _Label | None = None
    publication_date: date | None = None
    language: _Label | None = None
    document_series: _Label | None = None
    jurisdiction: _Label | None = None
    authority: _Label | None = None
    regulatory_status: _Label | None = None
    applicability: _Label | None = None
    rights: SourceRights = Field(default_factory=SourceRights)

    @property
    def id(self) -> UUID:
        return _source_id("revision", str(self.document_id), self.edition_key, self.original.sha256)


class PlainTextFragment(_Record):
    """A half-open range in the decoded text of one exact revision."""

    revision_id: UUID
    start: _Offset
    end: Annotated[int, Field(gt=0)]
    text: str

    @model_validator(mode="after")
    def check_range(self) -> Self:
        if self.end <= self.start or len(self.text) != self.end - self.start:
            raise ValueError("Text length must match a non-empty source range")
        return self

    @property
    def id(self) -> UUID:
        return _source_id("utf8-text-fragment-v1", str(self.revision_id), self.start, self.end)


@dataclass(frozen=True, slots=True)
class PlainTextSource:
    """Verify original bytes and use Unicode code-point offsets without rewriting text."""

    revision: SourceRevision
    original: InitVar[bytes]
    _text: str = field(init=False, repr=False)

    def __post_init__(self, original: bytes) -> None:
        if self.revision.media_type != "text/plain":
            raise SourceIntegrityError("The UTF-8 text source requires text/plain")
        self.revision.original.verify(original)
        text = original.decode("utf-8")
        if "\0" in text:
            raise SourceIntegrityError("Plain text with NUL characters is not supported")
        object.__setattr__(self, "_text", text)

    def capture(self, start: int, end: int) -> PlainTextFragment:
        if not 0 <= start < end <= len(self._text):
            raise SourceIntegrityError("The text range is outside the revision")
        return PlainTextFragment(
            revision_id=self.revision.id,
            start=start,
            end=end,
            text=self._text[start:end],
        )

    def resolve(self, fragment: PlainTextFragment) -> str:
        if fragment.revision_id != self.revision.id:
            raise SourceIntegrityError("The text anchor refers to a different revision")
        text = self.capture(fragment.start, fragment.end).text
        if fragment.text != text:
            raise SourceIntegrityError("The text anchor does not match the original text")
        return text
