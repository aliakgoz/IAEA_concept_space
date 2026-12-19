"""Local DOCX, HTML and XML imports with exact revision and element evidence."""

import subprocess
import sys
from contextlib import AbstractContextManager
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile
from typing import BinaryIO, Callable
from uuid import UUID

from psycopg import Connection
from psycopg.types.json import Jsonb

from core.knowledge_model.markup import FORMATS, MarkupLayout, MarkupSource
from core.knowledge_model.source import Permission, SourceDocument, SourceIntegrityError, SourceRevision, require_english
from core.source_traceability.archive import OriginalStore, SourceAccessDenied
from infrastructure.postgresql.records import insert_record
from infrastructure.postgresql.services import Service, ServiceDatabase
from infrastructure.postgresql.source_repository import SourceRepository

_MAX_SIZE = 4 * 1024**2
_MAX_OUTPUT = 8 * 1024**2


def _check(revision: SourceRevision) -> None:
    require_english(revision.language)
    if revision.rights.collection is not Permission.ALLOWED or not revision.rights.basis:
        raise SourceAccessDenied("Explicit collection rights and a basis are required")
    if revision.media_type not in FORMATS or not 0 < revision.original.byte_count <= _MAX_SIZE:
        raise SourceIntegrityError("Unsupported document format or size")


def approve_markup(admin: Connection, *, document: SourceDocument, revision: SourceRevision,
                   principal_id: UUID) -> UUID:
    """The operator supplies the trusted edition, media type, rights and fingerprint."""
    _check(revision)
    if document.id != revision.document_id:
        raise SourceIntegrityError("The document and edition do not match")
    fields = (revision.id, Jsonb(document.model_dump(mode="json")),
              Jsonb(revision.model_dump(mode="json")), principal_id)
    with admin.transaction():
        admin.execute(
            """INSERT INTO esku.markup_permit (revision_id, document, revision, principal_id)
               SELECT %s, %s, %s, principal_id FROM esku.service_identity
               WHERE principal_id = %s AND service = 'source' ON CONFLICT DO NOTHING""", fields,
        )
        if not admin.execute(
            """SELECT 1 FROM esku.markup_permit WHERE revision_id = %s AND document = %s
               AND revision = %s AND principal_id = %s AND revoked_at IS NULL""", fields,
        ).fetchone():
            raise SourceAccessDenied("Missing importer, conflicting or withdrawn permission")
    return revision.id


def withdraw_markup(admin: Connection, revision_id: UUID) -> bool:
    return admin.execute(
        """UPDATE esku.markup_permit SET revoked_at = clock_timestamp()
           WHERE revision_id = %s AND revoked_at IS NULL""", (revision_id,),
    ).rowcount == 1


def _parse(revision: SourceRevision, raw: bytes) -> MarkupLayout:
    _check(revision)
    revision.original.verify(raw)
    args = [sys.executable, "-I", "-B", str(Path(__file__).resolve().with_name("markup_worker.py")),
            FORMATS[revision.media_type], str(revision.id)]
    with TemporaryDirectory() as directory, TemporaryFile(dir=directory) as out:
        try:
            result = subprocess.run(args, cwd=directory, input=raw, stdout=out,
                                    stderr=subprocess.DEVNULL, env={"LANG": "C.UTF-8"}, timeout=8)
        except subprocess.TimeoutExpired:
            raise SourceIntegrityError("Document reader timed out") from None
        if result.returncode or out.tell() > _MAX_OUTPUT:
            raise SourceIntegrityError("Unsupported or invalid document structure")
        out.seek(0)
        try:
            return MarkupLayout.model_validate_json(out.read())
        except (ValueError, RecursionError):
            raise SourceIntegrityError("Invalid element output") from None


def _verified(revision_id, revision, saved, originals):
    _check(revision)
    if revision.id != revision_id:
        raise SourceIntegrityError("Revision identity mismatch")
    try:
        layout = MarkupLayout.model_validate_json(saved)
    except ValueError:
        raise SourceIntegrityError("Invalid saved element layout") from None
    raw = originals.get(revision.original)
    # Recreate paths and exact text. Preserve the initial engine version across patch upgrades.
    rebuilt = _parse(revision, raw)
    if rebuilt.model_copy(update={"engine": layout.engine}) != layout:
        raise SourceIntegrityError("The elements no longer match the original")
    return MarkupSource(revision, raw, layout)


def import_markup(
    database: ServiceDatabase, originals: OriginalStore, revision_id: UUID,
    open_original: Callable[[], AbstractContextManager[BinaryIO]],
) -> MarkupSource:
    """Lock the approval before opening a trusted local stream. Never follow document URLs."""
    with database.connect(Service.SOURCE) as db, db.transaction():
        row = db.execute(
            """SELECT document::text, revision::text, layout::text
               FROM esku.source_markup(%s)""", (revision_id,),
        ).fetchone()
        if row is None:
            raise SourceAccessDenied("No active permission for this importer")
        document = SourceDocument.model_validate_json(row[0])
        revision = SourceRevision.model_validate_json(row[1])
        _check(revision)
        if revision.id != revision_id or document.id != revision.document_id:
            raise SourceIntegrityError("Invalid edition or document")
        with open_original() as stream:
            raw = stream.read(revision.original.byte_count + 1)
        revision.original.verify(raw)
        if row[2] is not None:
            return _verified(revision_id, revision, row[2], originals)
        source = MarkupSource(revision, raw, _parse(revision, raw))
        originals.put(revision.original, raw)
        insert_record(db, "source_document", document)
        if not insert_record(db, "source_revision", revision):
            raise SourceIntegrityError("Existing edition lacks a layout")
        repo = SourceRepository(db)
        for section, span in source.sections:
            insert_record(db, "plain_text_fragment", span)
            repo.register_section(section)
        for anchor in source.anchors:
            insert_record(db, "plain_text_fragment", anchor.fragment)
            repo.register_statement(anchor.statement)
        db.execute("INSERT INTO esku.markup_layout (revision_id, record) VALUES (%s, %s)",
                   (revision_id, Jsonb(source.layout.model_dump(mode="json"))))
        db.execute("""INSERT INTO esku.outbox_event (revision_id, event_type)
                      VALUES (%s, 'source_revision_registered')""", (revision_id,))
        return source


def read_markup(database: ServiceDatabase, originals: OriginalStore, revision_id: UUID) -> MarkupSource:
    with database.connect(Service.READER) as db:
        row = db.execute("SELECT revision::text, layout::text FROM esku.reader_markup(%s)",
                         (revision_id,)).fetchone()
    if row is None:
        raise SourceAccessDenied("Original and element access denied")
    return _verified(revision_id, SourceRevision.model_validate_json(row[0]), row[1], originals)
