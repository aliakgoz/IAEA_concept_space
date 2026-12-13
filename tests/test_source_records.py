from hashlib import sha256

import pytest
from pydantic import ValidationError

from core.knowledge_model.source import (
    OriginalContent,
    Permission,
    PlainTextFragment,
    PlainTextSource,
    SourceDocument,
    SourceIntegrityError,
    SourceRevision,
    SourceRights,
)


def test_stable_identity_keeps_content_and_edition_distinct(document, original, source, make_source):
    assert SourceDocument.model_validate_json(document.model_dump_json()).id == document.id
    assert SourceDocument(key="another.example:reading-room").id != document.id
    assert make_source(original).revision.id == source.revision.id

    same_bytes = make_source(original, edition_key="second")
    changed_bytes = make_source(original + b"Correction")
    assert same_bytes.revision.original.sha256 == source.revision.original.sha256
    assert len({source.revision.id, same_bytes.revision.id, changed_bytes.revision.id}) == 3


def test_fragment_round_trip_keeps_exact_unicode_range(original, source):
    first_line = source.capture(0, 8)
    assert first_line.text.encode("utf-8") == original[:12]
    assert first_line.text == "Café 📚\r\n"
    assert source.capture(8, 21).text == source.capture(23, 36).text
    assert source.capture(8, 21).id != source.capture(23, 36).id

    revision = SourceRevision.model_validate_json(source.revision.model_dump_json())
    restored = PlainTextFragment.model_validate_json(first_line.model_dump_json())
    assert restored.id == first_line.id
    assert revision == source.revision
    assert PlainTextSource(revision, original).resolve(restored) == first_line.text
    assert revision.original.object_key == "sha256/" + sha256(original).hexdigest()


def test_rejects_changed_bytes_and_forged_anchor(original, source, make_source):
    with pytest.raises(SourceIntegrityError, match="fingerprint"):
        PlainTextSource(source.revision, b"X" + original[1:])

    anchor = source.capture(0, 4)
    forged = PlainTextFragment(revision_id=anchor.revision_id, start=0, end=4, text="fake")
    with pytest.raises(SourceIntegrityError, match="does not match"):
        source.resolve(forged)
    with pytest.raises(SourceIntegrityError, match="different revision"):
        make_source(original, edition_key="second").resolve(anchor)


@pytest.mark.parametrize("start,end", [(-1, 2), (3, 3), (0, 100), (3, 2)])
def test_rejects_invalid_anchor_ranges(source, start, end):
    with pytest.raises(SourceIntegrityError, match="outside"):
        source.capture(start, end)


@pytest.mark.parametrize("original,error", [(b"\xff", UnicodeDecodeError), (b"a\x00b", SourceIntegrityError)])
def test_rejects_unsupported_text_bytes(make_source, original, error):
    with pytest.raises(error):
        make_source(original)


def test_records_validate_strictly_and_preserve_separate_rights(source):
    assert SourceRights().collection is Permission.UNKNOWN
    assert SourceRights().ai_processing is Permission.UNKNOWN
    assert SourceRights().redistribution is Permission.UNKNOWN
    assert source.revision.source_url is not None
    assert source.revision.rights.ai_processing is Permission.PROHIBITED
    with pytest.raises(ValidationError):
        source.revision.rights.ai_processing = Permission.ALLOWED
    with pytest.raises(ValidationError):
        OriginalContent(sha256="x" * 64, byte_count=4)
    with pytest.raises(ValidationError):
        PlainTextFragment(revision_id=source.revision.id, start=True, end=3, text="ab")
    with pytest.raises(ValidationError):
        PlainTextFragment(revision_id=source.revision.id, start=0, end=3, text="ab")
