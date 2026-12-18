"""Private revision comparisons and explicit operator decisions for digital PDFs."""

from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from psycopg import Connection
from psycopg.types.json import Jsonb
from pydantic import Field

from core.knowledge_model.structure import PROFILE
from core.knowledge_model.records import Label, Record
from core.knowledge_model.relations import AtomReference
from core.knowledge_model.source import SourceIntegrityError, SourceRevision
from core.source_traceability.archive import OriginalStore, SourceAccessDenied
from core.source_traceability.revisions import (
    Impact, RevisionDelta, RevisionReport, compare_blocks,
)
from infrastructure.pdf_import import _checked_order
from infrastructure.postgresql.services import Service, ServiceDatabase

_IMPACT = (Path(__file__).parent / "postgresql" / "revision_impact.sql").read_text(encoding="utf-8")


class Supersession(Record):
    request_id: UUID
    previous: UUID
    replacement: UUID
    reason: Annotated[Label, Field(max_length=1024)]


class RevisionHistory(Record):
    applicability: str | None
    regulatory_status: str | None
    recorded_from: datetime | None
    superseded_at: datetime | None

    @property
    def state(self) -> Literal["unlinked", "latest_recorded", "superseded"]:
        if self.superseded_at is not None:
            return "superseded"
        return "latest_recorded" if self.recorded_from is not None else "unlinked"


def _history(row) -> RevisionHistory:
    if row is None:
        raise SourceAccessDenied("PDF access denied")
    return RevisionHistory(applicability=row[0], regulatory_status=row[1],
                           recorded_from=row[2], superseded_at=row[3])


def revision_history(database: ServiceDatabase, revision_id: UUID) -> RevisionHistory:
    """These are operator decision times. The source's legal dates are separate."""
    with database.connect(Service.READER) as db:
        return _history(db.execute("SELECT * FROM esku.reader_pdf_history(%s)", (revision_id,)).fetchone())


def _compare(db: Connection, originals: OriginalStore, before: UUID, after: UUID) -> RevisionDelta:
    if before == after:
        raise SourceIntegrityError("Select two distinct revisions")
    rows = db.execute(
        """SELECT t.id, r.revision::text, r.layout::text, r.reading::text
           FROM unnest(%s::uuid[]) AS t(id)
           CROSS JOIN LATERAL esku.reader_pdf_order(t.id, %s) r""", ([before, after], PROFILE),
    ).fetchall()
    records = {key: payload for key, *payload in rows}
    if len(records) != 2:
        raise SourceAccessDenied("Both revisions require active reader access")
    if len({SourceRevision.model_validate_json(row[0]).document_id for row in records.values()}) != 1:
        raise SourceIntegrityError("Revisions must belong to the same document")
    old = _checked_order(records[before], originals, before, PROFILE)
    new = _checked_order(records[after], originals, after, PROFILE)
    return compare_blocks(*old, *new)


def compare_pdf(
    reader: ServiceDatabase, originals: OriginalStore, previous: UUID, replacement: UUID,
) -> RevisionDelta:
    """Read-only preview. Check both grants in one snapshot before either object is read."""
    with reader.connect(Service.READER) as db:
        return _compare(db, originals, previous, replacement)


def _affected_statements(db: Connection, delta: RevisionDelta) -> set[UUID]:
    # An unchanged paragraph in B can still have live evidence anchored to A when C changes it.
    frontier = {s for change in delta.changes if not change.retained for s in change.before}
    affected = frontier.copy()
    revision = delta.previous
    visited = set()
    while frontier:
        if revision in visited:
            raise SourceIntegrityError("Cycle in revision history")
        visited.add(revision)
        row = db.execute(
            """SELECT previous_id, report #> '{delta,changes}' FROM esku.pdf_revision_event
               WHERE replacement_id = %s""", (revision,),
        ).fetchone()
        if row is None:
            break
        revision, records = row
        frontier = {UUID(s) for r in records if r["kind"] in ("unchanged", "moved", "reflowed")
                    and any(UUID(k) in frontier for k in r["after"]) for s in r["before"]}
        affected.update(frontier)
    return affected


def _impact(db: Connection, delta: RevisionDelta) -> Impact:
    seeds = _affected_statements(db, delta)
    atoms = []
    groups = {"concept": [], "relationship": [], "inference": []}
    if seeds:
        for kind, key, version in db.execute(_IMPACT, {"ids": list(seeds)}):
            if kind == "atom":
                atoms.append(AtomReference(atom_id=key, version=version))
            else:
                groups[kind].append(key)
    return Impact(atoms=tuple(atoms), concepts=tuple(groups["concept"]),
                  relationships=tuple(groups["relationship"]), inferences=tuple(groups["inference"]))


def supersede_pdf(
    admin: Connection, reader: ServiceDatabase, originals: OriginalStore, request: Supersession,
) -> RevisionReport:
    """Record an operator decision and its review set atomically. Never edit past evidence."""
    if request.previous == request.replacement:
        raise SourceIntegrityError("Select two distinct revisions")
    ids = [request.previous, request.replacement]
    with reader.connect(Service.READER) as db, admin.transaction():
        principal, login = db.execute("SELECT principal_id, SESSION_USER FROM esku.current_service()").fetchone()
        # Lock both active permissions and reader grants for the duration of the decision.
        rows = admin.execute(
            """SELECT r.document_id FROM esku.pdf_permit p
               JOIN esku.source_revision r ON r.id = p.revision_id AND r.record = p.revision
               JOIN esku.pdf_layout l ON l.revision_id = r.id
               JOIN esku.original_read_grant g ON g.revision_id = r.id
               JOIN esku.service_identity s ON s.principal_id = g.principal_id
               WHERE p.revision_id = ANY(%s) AND p.revoked_at IS NULL
                 AND g.principal_id = %s AND s.service = 'reader' AND s.login_name = %s
               ORDER BY r.id FOR SHARE OF p, g, s""", (ids, principal, login),
        ).fetchall()
        if len(rows) != 2:
            raise SourceAccessDenied("Both revisions require active reader access")
        if rows[0] != rows[1]:
            raise SourceIntegrityError("Revisions must belong to the same document")
        document = rows[0][0]
        # Serialize changes for this document. The next statement sees the prior commit.
        admin.execute("SELECT id FROM esku.source_document WHERE id = %s FOR UPDATE", (document,))
        saved = admin.execute(
            """SELECT previous_id, replacement_id, reviewer_id, reason, operator_login = SESSION_USER,
                      report::text FROM esku.pdf_revision_event WHERE request_id = %s""",
            (request.request_id,),
        ).fetchone()
        if saved:
            if saved[:5] != (*ids, principal, request.reason, True):
                raise SourceIntegrityError("Conflicting revision request")
            return RevisionReport.model_validate_json(saved[5])
        last = admin.execute(
            """SELECT sequence_number, replacement_id FROM esku.pdf_revision_event
               WHERE document_id = %s ORDER BY sequence_number DESC LIMIT 1""", (document,),
        ).fetchone()
        if last and (last[1] != request.previous or admin.execute(
            "SELECT 1 FROM esku.pdf_revision_event WHERE previous_id = %s", (request.replacement,),
        ).fetchone()):
            raise SourceIntegrityError("Revision chain must advance from its latest recorded edition")
        delta = _compare(db, originals, *ids)
        report = RevisionReport(delta=delta, impact=_impact(admin, delta))
        admin.execute(
            """INSERT INTO esku.pdf_revision_event
               (request_id, document_id, previous_id, replacement_id, sequence_number,
                reviewer_id, reason, report)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            (request.request_id, document, *ids, last[0] + 1 if last else 1,
             principal, request.reason, Jsonb(report.model_dump(mode="json"))),
        )
        return report
