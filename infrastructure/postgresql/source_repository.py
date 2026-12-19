"""Write and retrieve canonical source records using PostgreSQL."""

from collections.abc import Sequence
from uuid import UUID

from psycopg import Connection

from core.knowledge_model.source import (
    require_english,
    OriginalContent,
    PlainTextFragment,
    PlainTextSource,
    SourceDocument,
    SourceIntegrityError,
    SourceRevision,
    SourceSection,
    SourceStatement,
)
from infrastructure.postgresql.records import insert_record, read_record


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
        require_english(revision.language)
        if revision.document_id != document.id:
            raise SourceIntegrityError("The revision belongs to a different document")
        fragments = sorted(fragments, key=lambda fragment: (fragment.start, fragment.end))
        for fragment in fragments:
            source.resolve(fragment)

        with self._connection.transaction():
            insert_record(self._connection, "source_document", document)
            new_revision = insert_record(self._connection, "source_revision", revision)
            for fragment in fragments:
                insert_record(self._connection, "plain_text_fragment", fragment)
            if new_revision:
                self._connection.execute(
                    """
                    INSERT INTO esku.outbox_event (revision_id, event_type)
                    VALUES (%s, 'source_revision_registered')
                    """,
                    (revision.id,),
                )

    def get_document(self, document_id: UUID) -> SourceDocument | None:
        return read_record(self._connection, "source_document", SourceDocument, document_id)

    def get_revision(self, revision_id: UUID) -> SourceRevision | None:
        return read_record(self._connection, "source_revision", SourceRevision, revision_id)

    def get_fragment(self, fragment_id: UUID) -> PlainTextFragment | None:
        return read_record(self._connection, "plain_text_fragment", PlainTextFragment, fragment_id)

    def register_section(self, section: SourceSection) -> None:
        self._check_section_span(section.parent_id, section.fragment_id)
        insert_record(self._connection, "source_section", section)

    def get_section(self, section_id: UUID) -> SourceSection | None:
        return read_record(self._connection, "source_section", SourceSection, section_id)

    def register_statement(self, statement: SourceStatement) -> None:
        self._check_section_span(statement.section_id, statement.fragment_id)
        insert_record(self._connection, "source_statement", statement)

    def get_statement(self, statement_id: UUID) -> SourceStatement | None:
        return read_record(self._connection, "source_statement", SourceStatement, statement_id)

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

    def _check_section_span(self, section_id: UUID | None, fragment_id: UUID) -> None:
        if section_id is None:
            return
        row = self._connection.execute(
            """
            SELECT 1
            FROM esku.source_section AS section
            JOIN esku.plain_text_fragment AS parent ON parent.id = section.fragment_id
            JOIN esku.plain_text_fragment AS child
                ON child.id = %s AND child.revision_id = parent.revision_id
            WHERE section.id = %s AND child.start_offset >= parent.start_offset
              AND child.end_offset <= parent.end_offset
            """,
            (fragment_id, section_id),
        ).fetchone()
        if row is None:
            raise SourceIntegrityError("The fragment is outside the parent section")
