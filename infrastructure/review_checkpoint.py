"""Rebuild an unresolved review from private input and live source evidence."""

from uuid import UUID

from pydantic import TypeAdapter

from core.knowledge_model.entailment import Digest, fingerprint
from core.knowledge_model.records import Record
from core.knowledge_model.source import SourceIntegrityError
from core.source_traceability.archive import SourceAccessDenied
from infrastructure.hybrid_search import recheck
from infrastructure.postgresql.services import Service
from infrastructure.semantic_review import REVIEW_POLICY, Item, Receipt, Request, reopen, review

_DIGEST = TypeAdapter(Digest)


class Ticket(Record):
    revision: UUID
    key: Digest


def _ticket(receipt: Receipt, observation: str | None) -> Ticket:
    """A frozen experiment or comparison is a dependency, never proof of support."""
    if observation is not None:
        _DIGEST.validate_python(observation, strict=True)
    value = fingerprint(["review-checkpoint/1", receipt.policy, receipt.digest, observation])
    return Ticket(revision=receipt.request.revision, key=value)


def _load(db, ticket):
    row = db.execute(
        "SELECT evidence, candidates FROM esku.review_checkpoint WHERE revision_id=%s AND ticket=%s",
        (ticket.revision, ticket.key),
    ).fetchone()
    if not row:
        raise SourceAccessDenied("Review is missing or unavailable")
    return row[0], tuple(row[1])


def remember(reader, originals, request: Request, *, observation: str | None = None) -> Ticket:
    """Store a replay reference. The caller keeps the query and any original observation privately."""
    receipt, _ = review(reader, originals, request)
    ticket = _ticket(receipt, observation)
    with reader.connect(Service.READER) as db, db.transaction():
        db.execute(
            """INSERT INTO esku.review_checkpoint (owner_id, revision_id, ticket, evidence, candidates)
               SELECT principal_id, %s, %s, %s, %s FROM esku.current_service()
               ON CONFLICT DO NOTHING""",
            (ticket.revision, ticket.key, receipt.digest, list(request.candidates)),
        )
        if _load(db, ticket) != (receipt.digest, request.candidates):
            raise SourceIntegrityError("Conflicting review checkpoint")
    recheck(reader, ticket.revision)
    return ticket


def resume(reader, originals, ticket: Ticket, query: str, *,
           observation: str | None = None) -> tuple[Receipt, tuple[Item, ...]]:
    """Reopen only after checking the account, observation, query, order and source edition."""
    with reader.connect(Service.READER) as db:
        evidence, candidates = _load(db, ticket)
    request = Request(revision=ticket.revision, query=query, candidates=candidates)
    receipt = Receipt(request=request, policy=REVIEW_POLICY, digest=evidence)
    if _ticket(receipt, observation) != ticket:
        raise SourceIntegrityError("Changed review policy or observation")
    items = reopen(reader, originals, receipt)
    return receipt, items
