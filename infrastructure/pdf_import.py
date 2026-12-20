"""Operator authorization, native PDF import and access-controlled evidence retrieval."""

from contextlib import AbstractContextManager
from typing import BinaryIO, Callable
from uuid import UUID

from psycopg import Connection
from psycopg.types.json import Jsonb

from core.knowledge_model.bibliography import Citation
from core.knowledge_model.pdf import PdfLayout, PdfSource
from core.knowledge_model.reading import PROFILE, ReadingOrder
from core.knowledge_model.source import (
    require_english,
    OriginalContent, Permission, SourceDocument, SourceIntegrityError, SourceRevision, SourceRights,
)
from core.source_traceability.archive import OriginalStore, SourceAccessDenied
from core.source_traceability.reading import build_order
from core.knowledge_model.structure import PROFILE as STRUCTURED
from core.source_traceability.structure import build_structure
from infrastructure.iaea_files import match_file
from infrastructure.pdf_parser import PdfLimits, parse_pdf
from infrastructure.postgresql.records import insert_record, read_record
from infrastructure.postgresql.services import Service, ServiceDatabase
from infrastructure.postgresql.source_repository import SourceRepository


def approve_pdf(
    admin: Connection, *, citation_id: UUID, principal_id: UUID, document: SourceDocument,
    edition_key: str, original: OriginalContent, rights: SourceRights,
    language: str | None = None, jurisdiction: str | None = None, authority: str | None = None,
    applicability: str | None = None, regulatory_status: str | None = None,
) -> SourceRevision:
    """Record a trusted decision and fingerprint. Do not open or fetch the file here."""
    require_english(language)
    if rights.collection is not Permission.ALLOWED or not rights.basis:
        raise SourceAccessDenied("File-specific permission and a recorded basis are required")
    if not 0 < original.byte_count <= PdfLimits.size:
        raise SourceIntegrityError("PDF size limit")
    with admin.transaction():
        citation = read_record(admin, "public_citation", Citation, citation_id)
        if citation is None:
            raise SourceIntegrityError("Unknown publication")
        file = match_file(original)
        if file is not None:
            if not file.copy_allowed:
                raise SourceAccessDenied("Viewing only. No text import for this file")
            if (file.code, file.year, file.isbn, file.language) != (
                    citation.code, citation.year, citation.isbn, language):
                raise SourceIntegrityError("File does not match the selected English edition")
            if rights.ai_processing == Permission.ALLOWED or rights.redistribution == Permission.ALLOWED:
                raise SourceAccessDenied("Personal-use review covers only local, non-model processing")
        revision = SourceRevision(
            document_id=document.id, edition_key=edition_key, original=original,
            media_type="application/pdf", source_url=file.url if file else citation.source_url, title=citation.title,
            document_series=citation.series, publisher=citation.publisher, language=language,
            jurisdiction=jurisdiction, authority=authority, applicability=applicability,
            regulatory_status=regulatory_status, rights=rights,
        )
        doc_json = Jsonb(document.model_dump(mode="json"))
        revision_json = Jsonb(revision.model_dump(mode="json"))
        admin.execute(
            """INSERT INTO esku.pdf_permit (revision_id, citation_id, principal_id, document, revision)
               SELECT %s, %s, s.principal_id, %s, %s FROM esku.service_identity s
               WHERE s.principal_id = %s AND s.service = 'source' ON CONFLICT DO NOTHING""",
            (revision.id, citation_id, doc_json, revision_json, principal_id),
        )
        if not admin.execute(
            """SELECT 1 FROM esku.pdf_permit WHERE revision_id = %s AND citation_id = %s
               AND principal_id = %s AND document = %s AND revision = %s AND revoked_at IS NULL""",
            (revision.id, citation_id, principal_id, doc_json, revision_json),
        ).fetchone():
            raise SourceAccessDenied("Missing importer, conflicting or withdrawn PDF permission")
    return revision


def withdraw_pdf(admin: Connection, revision_id: UUID) -> bool:
    """Block new imports and reads. Keep revision history and the original."""
    return admin.execute(
        """UPDATE esku.pdf_permit SET revoked_at = clock_timestamp()
           WHERE revision_id = %s AND revoked_at IS NULL""", (revision_id,),
    ).rowcount == 1


def _save_order(db: Connection, source: PdfSource) -> None:
    for build in (build_order, build_structure):
        plan = build(source)
        db.execute(
            "SELECT esku.save_pdf_reading(%s, %s)",
            (source.revision.id, Jsonb(plan.model_dump(mode="json"))),
        )


def _persist(db: Connection, document: SourceDocument, source: PdfSource) -> None:
    repository = SourceRepository(db)
    insert_record(db, "source_document", document)
    if not insert_record(db, "source_revision", source.revision):
        raise SourceIntegrityError("Existing PDF revision is missing a layout")
    for page in source.evidence():
        insert_record(db, "plain_text_fragment", page.span)
        repository.register_section(page.section)
        for anchor in page.anchors:
            if anchor.fragment != page.span:
                insert_record(db, "plain_text_fragment", anchor.fragment)
            repository.register_statement(anchor.statement)
    db.execute(
        "INSERT INTO esku.pdf_layout (revision_id, record) VALUES (%s, %s)",
        (source.revision.id, Jsonb(source.layout.model_dump(mode="json"))),
    )
    _save_order(db, source)
    db.execute(
        """INSERT INTO esku.outbox_event (revision_id, event_type)
           VALUES (%s, 'source_revision_registered')""", (source.revision.id,),
    )


def import_pdf(
    database: ServiceDatabase, originals: OriginalStore, revision_id: UUID,
    open_original: Callable[[], AbstractContextManager[BinaryIO]], limits: PdfLimits = PdfLimits(),
) -> PdfSource:
    """Use a trusted lazy local opener. No path, URL or identity comes from the document."""
    with database.connect(Service.SOURCE) as db, db.transaction():
        source = _import_checked(db, originals, revision_id, open_original, limits)
        assert source is not None
        return source


def _import_checked(
    db: Connection, originals: OriginalStore, revision_id: UUID,
    open_original: Callable[[], AbstractContextManager[BinaryIO]], limits: PdfLimits,
    *, batch_citation: UUID | None = None,
) -> PdfSource | None:
    """Run in a transaction. Only a batch can skip a completed citation/revision pair."""
    row = db.execute(
        """SELECT document::text, revision::text, citation_id, layout::text
           FROM esku.source_pdf(%s)""", (revision_id,),
    ).fetchone()
    if row is None or (batch_citation is not None and row[2] != batch_citation):
        raise SourceAccessDenied("No active PDF permission for this importer")
    document = SourceDocument.model_validate_json(row[0])
    revision = SourceRevision.model_validate_json(row[1])
    require_english(revision.language)
    if (revision.id != revision_id or revision.document_id != document.id
            or revision.media_type != "application/pdf"
            or revision.rights.collection is not Permission.ALLOWED or not revision.rights.basis):
        raise SourceAccessDenied("Invalid PDF permission")
    if not 0 < revision.original.byte_count <= limits.size:
        raise SourceIntegrityError("PDF size limit")
    if batch_citation is not None and row[3] is not None:
        # A committed layout is the restart checkpoint. The permission is still locked.
        layout = PdfLayout.model_validate_json(row[3])
        if layout.citation_id != batch_citation or layout.revision_id != revision_id:
            raise SourceIntegrityError("Conflicting PDF checkpoint")
        return None
    with open_original() as stream:
        raw = stream.read(revision.original.byte_count + 1)
    revision.original.verify(raw)
    if row[3] is not None:
        layout = PdfLayout.model_validate_json(row[3])
        if layout.citation_id != row[2]:
            raise SourceIntegrityError("Conflicting PDF citation")
        prior = PdfSource(revision, originals.get(revision.original), layout)
        _save_order(db, prior)
        return prior

    parsed = parse_pdf(raw, limits)
    layout = PdfLayout(
        revision_id=revision.id, citation_id=row[2], text=parsed, quality=parsed.quality(),
    )
    source = PdfSource(revision, raw, layout)
    originals.put(revision.original, raw)
    _persist(db, document, source)
    return source


def read_pdf(database: ServiceDatabase, originals: OriginalStore, revision_id: UUID) -> PdfSource:
    with database.connect(Service.READER) as db:
        row = db.execute(
            "SELECT revision::text, layout::text FROM esku.reader_pdf(%s)", (revision_id,),
        ).fetchone()
    return _checked_source(row, originals, revision_id)


def _checked_source(row, originals: OriginalStore, revision_id: UUID) -> PdfSource:
    if row is None:
        raise SourceAccessDenied("PDF access denied")
    revision = SourceRevision.model_validate_json(row[0])
    require_english(revision.language)
    if revision.id != revision_id:
        raise SourceIntegrityError("Stored PDF revision mismatch")
    layout = PdfLayout.model_validate_json(row[1])
    return PdfSource(revision, originals.get(revision.original), layout)


def read_order(
    database: ServiceDatabase, originals: OriginalStore, revision_id: UUID,
    *, profile: str = PROFILE,
) -> tuple[PdfSource, ReadingOrder]:
    """Resolve the original and check the stored order under one identity and snapshot."""
    if profile not in (PROFILE, STRUCTURED):
        raise ValueError("Unknown reading profile")
    with database.connect(Service.READER) as db:
        row = db.execute(
            """SELECT revision::text, layout::text, reading::text
               FROM esku.reader_pdf_order(%s, %s)""", (revision_id, profile),
        ).fetchone()
    return _checked_order(row, originals, revision_id, profile)


def _checked_order(row, originals: OriginalStore, revision_id: UUID, profile: str):
    source = _checked_source(row, originals, revision_id)
    order = build_structure(source) if profile == STRUCTURED else build_order(source)
    # A legacy revision can lack this profile. Readers derive it without writing.
    if row[2] is not None:
        try:
            stored = type(order).model_validate_json(row[2])
        except ValueError:
            raise SourceIntegrityError("Invalid stored PDF order") from None
        if stored != order:
            raise SourceIntegrityError("PDF order does not match its source")
        return source, stored
    return source, order
