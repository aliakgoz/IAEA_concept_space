"""Write and retrieve canonical source records using PostgreSQL."""

from collections.abc import Sequence
from typing import TypeVar
from uuid import UUID

from psycopg import Connection, sql
from psycopg.types.json import Jsonb

from core.knowledge_model.source import (
    OriginalContent,
    PlainTextFragment,
    PlainTextSource,
    SourceDocument,
    SourceIntegrityError,
    SourceRevision,
)

_SourceRecord = TypeVar("_SourceRecord", SourceDocument, SourceRevision, PlainTextFragment)


class SourceRepository:
    """Store canonical source records and local original-read grants."""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def register_text_source(
        self,
        document: SourceDocument,
        source: PlainTextSource,
        fragments: Sequence[PlainTextFragment] = (),
    ) -> None:
        """Register a revision, its fragments and its creation event in one transaction."""
        revision = source.revision
        if revision.document_id != document.id:
            raise SourceIntegrityError("The revision belongs to a different document")
        fragments = sorted(fragments, key=lambda fragment: (fragment.start, fragment.end))
        for fragment in fragments:
            source.resolve(fragment)

        with self._connection.transaction():
            self._store("source_document", document)
            new_revision = self._store("source_revision", revision)
            for fragment in fragments:
                self._store("plain_text_fragment", fragment)
            if new_revision:
                self._connection.execute(
                    """
                    INSERT INTO esku.outbox_event (revision_id, event_type)
                    VALUES (%s, 'source_revision_registered')
                    """,
                    (revision.id,),
                )

    def get_document(self, document_id: UUID) -> SourceDocument | None:
        return self._read("source_document", SourceDocument, document_id)

    def get_revision(self, revision_id: UUID) -> SourceRevision | None:
        return self._read("source_revision", SourceRevision, revision_id)

    def get_fragment(self, fragment_id: UUID) -> PlainTextFragment | None:
        return self._read("plain_text_fragment", PlainTextFragment, fragment_id)

    def grant_original_read(self, *, revision_id: UUID, principal_id: UUID) -> None:
        self._connection.execute(
            """
            INSERT INTO esku.original_read_grant (revision_id, principal_id)
            VALUES (%s, %s) ON CONFLICT DO NOTHING
            """,
            (revision_id, principal_id),
        )

    def revoke_original_read(self, *, revision_id: UUID, principal_id: UUID) -> None:
        self._connection.execute(
            "DELETE FROM esku.original_read_grant WHERE revision_id = %s AND principal_id = %s",
            (revision_id, principal_id),
        )

    def authorized_original(self, revision_id: UUID, principal_id: UUID) -> OriginalContent | None:
        row = self._connection.execute(
            "SELECT esku.authorized_original(%s, %s)::text",
            (revision_id, principal_id),
        ).fetchone()
        if row is None or row[0] is None:
            return None
        return OriginalContent.model_validate_json(row[0])

    def _store(self, table: str, record: _SourceRecord) -> bool:
        query = sql.SQL(
            "INSERT INTO esku.{} (id, record) VALUES (%s, %s) ON CONFLICT DO NOTHING"
        ).format(sql.Identifier(table))
        cursor = self._connection.execute(query, (record.id, Jsonb(record.model_dump(mode="json"))))
        if cursor.rowcount == 1:
            return True
        stored = self._read(table, type(record), record.id)
        if stored != record:
            raise SourceIntegrityError(f"Conflicting canonical record for {record.id}")
        return False

    def _read(self, table: str, model: type[_SourceRecord], record_id: UUID) -> _SourceRecord | None:
        query = sql.SQL("SELECT record::text FROM esku.{} WHERE id = %s").format(sql.Identifier(table))
        row = self._connection.execute(query, (record_id,)).fetchone()
        if row is None:
            return None
        record = model.model_validate_json(row[0])
        if record.id != record_id:
            raise SourceIntegrityError("Stored source identity does not match its key")
        return record
