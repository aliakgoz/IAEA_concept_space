from datetime import date

import pytest

from core.knowledge_model.source import (
    OriginalContent,
    Permission,
    PlainTextSource,
    SourceDocument,
    SourceRevision,
    SourceRights,
)


@pytest.fixture
def document():
    return SourceDocument(key="example.test:reading-room")


@pytest.fixture
def original():
    return "Café 📚\r\nKaynak metin.\r\nKaynak metin.\r\n".encode("utf-8")


@pytest.fixture
def make_source(document):
    def make(original: bytes, edition_key: str = "first") -> PlainTextSource:
        revision = SourceRevision(
            document_id=document.id,
            edition_key=edition_key,
            original=OriginalContent.from_bytes(original),
            title="Example reading room guide",
            media_type="text/plain",
            publisher="Example Publisher",
            authors=("Test author",),
            publication_date=date(2026, 12, 13),
            source_url="https://example.test/reading-room",
            language="tr",
            applicability="Test fixture only",
            rights=SourceRights(
                collection=Permission.ALLOWED,
                ai_processing=Permission.PROHIBITED,
                redistribution=Permission.ALLOWED,
                basis="Text authored for this test",
            ),
        )
        return PlainTextSource(revision, original)

    return make


@pytest.fixture
def source(make_source, original):
    return make_source(original)
