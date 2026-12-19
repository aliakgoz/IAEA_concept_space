"""Coordinate exact originals with canonical source records."""

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from core.knowledge_model.source import (
    require_english,
    OriginalContent,
    Permission,
    PlainTextFragment,
    PlainTextSource,
    SourceDocument,
    SourceIntegrityError,
    SourceRevision,
)


class SourceAccessDenied(PermissionError):
    """The requested source operation lacks permission."""


class OriginalStore(Protocol):
    def put(self, fingerprint: OriginalContent, original: bytes) -> None: ...

    def get(self, fingerprint: OriginalContent) -> bytes: ...


class SourceCatalog(Protocol):
    def register_text_source(
        self,
        document: SourceDocument,
        source: PlainTextSource,
        fragments: Sequence[PlainTextFragment],
    ) -> None: ...

    def authorized_original(
        self, revision_id: UUID, principal_id: UUID
    ) -> OriginalContent | None: ...


class SourceArchive:
    def __init__(self, catalog: SourceCatalog, originals: OriginalStore) -> None:
        self._catalog = catalog
        self._originals = originals

    def register_text_source(
        self,
        document: SourceDocument,
        revision: SourceRevision,
        original: bytes,
        ranges: Sequence[tuple[int, int]] = (),
    ) -> tuple[PlainTextFragment, ...]:
        """Register permitted text and the source ranges requested by the caller."""
        require_english(revision.language)
        if revision.rights.collection is not Permission.ALLOWED:
            raise SourceAccessDenied("Collection permission is required")
        if revision.document_id != document.id:
            raise SourceIntegrityError("The revision belongs to a different document")
        source = PlainTextSource(revision, original)
        fragments = tuple(source.capture(start, end) for start, end in ranges)

        self._originals.put(revision.original, original)
        self._catalog.register_text_source(document, source, fragments)
        return fragments

    def read_original(self, *, revision_id: UUID, principal_id: UUID) -> bytes:
        """Read for a principal already authenticated by the calling service."""
        fingerprint = self._catalog.authorized_original(revision_id, principal_id)
        if fingerprint is None:
            raise SourceAccessDenied("Original source access denied")
        return self._originals.get(fingerprint)
