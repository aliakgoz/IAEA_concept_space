"""Immutable source records and UTF-8 text anchors."""

import re
from dataclasses import InitVar, dataclass, field
from datetime import date
from enum import StrEnum
from hashlib import sha256
from typing import Annotated, Self
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from core.knowledge_model.records import IdentifiedRecord, Label, Record, RecordKey, record_id

_Sha256 = Annotated[str, StringConstraints(min_length=64, max_length=64, pattern=r"^[a-f0-9]+$")]
_Offset = Annotated[int, Field(ge=0)]


class SourceIntegrityError(ValueError):
    """Source bytes or text do not match the canonical record."""


def require_english(language: str | None) -> None:
    """Use reviewed metadata. Never infer an edition from its text or filename."""
    if not isinstance(language, str) or not re.fullmatch(
            r"en(?:-(?:[a-z]{2}|[0-9]{3}))?", language, re.ASCII | re.IGNORECASE):
        raise SourceIntegrityError("An explicitly identified English edition is required")


class Permission(StrEnum):
    UNKNOWN = "unknown"
    ALLOWED = "allowed"
    PROHIBITED = "prohibited"


class SourceRights(Record):
    collection: Permission = Permission.UNKNOWN
    ai_processing: Permission = Permission.UNKNOWN
    redistribution: Permission = Permission.UNKNOWN
    basis: Label | None = None


class SourceDocument(IdentifiedRecord):
    """A publisher-qualified key that stays the same across revisions."""

    key: RecordKey

    @property
    def id(self) -> UUID:
        return record_id("document", self.key)


class OriginalContent(Record):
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


class SourceRevision(IdentifiedRecord):
    document_id: UUID
    edition_key: RecordKey
    original: OriginalContent
    title: Label
    media_type: Label
    source_url: Label | None = None
    authors: tuple[Label, ...] = ()
    publisher: Label | None = None
    publication_date: date | None = None
    language: Label | None = None
    document_series: Label | None = None
    jurisdiction: Label | None = None
    authority: Label | None = None
    regulatory_status: Label | None = None
    applicability: Label | None = None
    rights: SourceRights = Field(default_factory=SourceRights)

    @property
    def id(self) -> UUID:
        return record_id("revision", str(self.document_id), self.edition_key, self.original.sha256)


class PlainTextFragment(IdentifiedRecord):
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
        return record_id("utf8-text-fragment-v1", str(self.revision_id), self.start, self.end)


class SourceSection(IdentifiedRecord):
    """Section metadata anchored to a fragment of its exact revision."""

    revision_id: UUID
    key: RecordKey
    fragment_id: UUID
    reading_order: _Offset
    heading: Label | None = None
    number: Label | None = None
    parent_id: UUID | None = None

    @property
    def id(self) -> UUID:
        return record_id("section", str(self.revision_id), self.key)


class SourceStatement(IdentifiedRecord):
    """An exact original statement located by a registered fragment."""

    revision_id: UUID
    fragment_id: UUID
    section_id: UUID | None = None

    @property
    def id(self) -> UUID:
        return record_id("statement", str(self.revision_id), str(self.fragment_id))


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
