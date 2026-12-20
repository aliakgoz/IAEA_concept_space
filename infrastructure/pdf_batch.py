"""Private edition readiness and restartable imports of approved local digital PDFs."""

import argparse
import json
import os
from collections import Counter
from collections.abc import Callable, Iterable
from contextlib import AbstractContextManager
from dataclasses import asdict, dataclass
from enum import StrEnum
from itertools import islice
from pathlib import Path
from typing import BinaryIO
from uuid import UUID

import psycopg
from botocore.exceptions import BotoCoreError, ClientError
from pydantic import SecretStr

from core.knowledge_model.bibliography import Citation
from core.knowledge_model.source import Permission, SourceIntegrityError
from core.source_traceability.archive import OriginalStore, SourceAccessDenied
from infrastructure.iaea_hierarchy import citations, hierarchy
from infrastructure.pdf_import import _import_checked
from infrastructure.pdf_parser import PdfLimits
from infrastructure.postgresql.services import Service, ServiceDatabase
from infrastructure.publications import pilot

POLICY = Path(__file__).resolve().parents[1] / "data" / "nroks" / "source_priority.json"
NOTICE = ("NROKS is an independent research initiative. It is not an official product "
          "or interpretation of any source organization.")
MAX_ITEMS = 500


def _normalize(value: str) -> str:
    return " ".join(value.casefold().split())


@dataclass(frozen=True)
class Priorities:
    """Match whole publisher names. Unlisted publishers come after the configured tiers."""

    tiers: tuple[frozenset[str], ...]

    @classmethod
    def load(cls, path: Path = POLICY) -> "Priorities":
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, list) or not data:
            raise ValueError("Expected a nonempty list of issuer tiers")
        tiers = []
        seen = set()
        for tier in data:
            if not isinstance(tier, list) or not tier:
                raise ValueError("Expected one or more publisher names per tier")
            names = set()
            for issuer in tier:
                if not isinstance(issuer, str) or not issuer.strip() or not issuer.isprintable():
                    raise ValueError("Invalid publisher name")
                name = _normalize(issuer)
                if name in seen:
                    raise ValueError("Duplicate publisher alias")
                seen.add(name)
                names.add(name)
            tiers.append(frozenset(names))
        return cls(tuple(tiers))

    def rank(self, publisher: str) -> int:
        name = _normalize(publisher)
        return next((n for n, tier in enumerate(self.tiers, 1) if name in tier), len(self.tiers) + 1)


@dataclass(frozen=True)
class FileStatus:
    revision_id: UUID
    collection: Permission
    ai_processing: Permission
    redistribution: Permission
    imported: bool


@dataclass(frozen=True)
class Edition:
    citation: Citation
    priority: int
    files: tuple[FileStatus, ...]

    @property
    def state(self) -> str:
        if not self.files:
            return "no_active_permit"
        if any(not file.imported for file in self.files):
            return "ready"
        return "imported"


def _bounded(items):
    result = tuple(islice(items, MAX_ITEMS + 1))
    if not 1 <= len(result) <= MAX_ITEMS:
        raise ValueError(f"Supply 1 to {MAX_ITEMS} items")
    return result


def readiness(
    database: ServiceDatabase, citation_ids: Iterable[UUID], priorities: Priorities | None = None,
) -> tuple[Edition, ...]:
    """Return registered editions only. Never infer a permission from a catalogue link."""
    ids = _bounded(citation_ids)
    if not all(isinstance(key, UUID) for key in ids):
        raise ValueError("Expected citation UUIDs")
    policy = priorities or Priorities.load()
    entries: dict[UUID, tuple[Citation, list[FileStatus]]] = {}
    with database.connect(Service.SOURCE) as db:
        rows = db.execute(
            """SELECT citation_id, citation::text, revision_id, collection, ai_processing,
                      redistribution, imported FROM esku.pdf_readiness(%s::uuid[])""",
            (list(dict.fromkeys(ids)),),
        )
        for key, payload, revision, collection, ai, distribution, imported in rows:
            if key not in entries:
                citation = Citation.model_validate_json(payload)
                if citation.id != key:
                    raise SourceIntegrityError("Citation identity mismatch")
                entries[key] = (citation, [])
            if revision is not None:
                if collection != Permission.ALLOWED:
                    raise SourceIntegrityError("Invalid collection decision")
                entries[key][1].append(FileStatus(
                    revision, Permission(collection), Permission(ai), Permission(distribution), imported,
                ))
    editions = (Edition(row, policy.rank(row.publisher), tuple(sorted(files, key=lambda f: f.revision_id)))
                for row, files in entries.values())
    # Only exact, verified editions receive a series position. Issuer tiers still apply first.
    rank = {row.id: (i, row) for i, row in enumerate(citations(hierarchy()))}

    def key(edition):
        row = edition.citation
        index, known = rank.get(row.id, (len(rank), None))
        return (edition.priority, index if known == row else len(rank), row.code.casefold(), row.isbn)

    return tuple(sorted(editions, key=key))


@dataclass(frozen=True)
class BatchItem:
    citation_id: UUID
    revision_id: UUID
    open_original: Callable[[], AbstractContextManager[BinaryIO]]


class Status(StrEnum):
    WITHHELD = "withheld"
    IMPORTED = "imported"
    ALREADY_IMPORTED = "already_imported"
    UNCHANGED = "unchanged"
    CHANGED = "changed"
    MISSING = "missing"
    DUPLICATE = "duplicate"
    INVALID = "invalid"
    UNAVAILABLE = "unavailable"
    DATABASE_ERROR = "database_error"


@dataclass(frozen=True)
class Outcome:
    position: int
    citation_id: UUID
    revision_id: UUID
    status: Status


def _attempt(db, originals, item, limits) -> Status:
    # Exit the transaction before reporting success. A deferred check can still fail at commit.
    try:
        with db.transaction():
            source = _import_checked(
                db, originals, item.revision_id, item.open_original, limits, batch_citation=item.citation_id,
            )
        return Status.ALREADY_IMPORTED if source is None else Status.IMPORTED
    except SourceAccessDenied:
        return Status.WITHHELD
    except ValueError:
        return Status.INVALID
    except (OSError, ClientError, BotoCoreError):
        return Status.UNAVAILABLE
    except psycopg.Error:
        if db.closed or db.broken:
            raise
        return Status.DATABASE_ERROR


def import_batch(
    database: ServiceDatabase, originals: OriginalStore, items: Iterable[BatchItem],
    *, priorities: Priorities | None = None, limits: PdfLimits = PdfLimits(),
) -> tuple[Outcome, ...]:
    """Return one outcome per input in processing order. Resubmit the manifest to restart."""
    batch = _bounded(items)
    for item in batch:
        if (not isinstance(item, BatchItem) or not isinstance(item.citation_id, UUID)
                or not isinstance(item.revision_id, UUID) or not callable(item.open_original)):
            raise ValueError("Expected a citation, an exact revision and a lazy opener")
    editions = readiness(database, (item.citation_id for item in batch), priorities)
    order = {e.citation.id: i for i, e in enumerate(editions)}
    eligible = {(e.citation.id, file.revision_id) for e in editions for file in e.files}
    seen = set()
    results = []
    with database.connect(Service.SOURCE) as db:
        for pos, item in sorted(enumerate(batch), key=lambda pair: order.get(pair[1].citation_id, len(order))):
            key = (item.citation_id, item.revision_id)
            if key in seen:
                status = Status.DUPLICATE
            elif key not in eligible:
                status = Status.WITHHELD
            else:
                status = _attempt(db, originals, item, limits)
            seen.add(key)
            results.append(Outcome(pos, *key, status))
    return tuple(results)


def pilot_report(database: ServiceDatabase, priorities: Priorities | None = None, *, active=False) -> dict:
    expected = {row.id: row for row in (citations(hierarchy()) if active else pilot())}
    rows = readiness(database, expected, priorities)
    if {row.citation.id: row.citation for row in rows} != expected:
        group = "hierarchy" if active else "pilot"
        raise SourceIntegrityError(f"Register and verify the complete {group} before reporting")
    return {
        "notice": NOTICE, "edition_count": len(rows), "counts": dict(Counter(e.state for e in rows)),
        "editions": [
            {"citation_id": str(e.citation.id), "code": e.citation.code, "isbn": e.citation.isbn,
             "priority": e.priority, "state": e.state,
             "files": [{**asdict(f), "revision_id": str(f.revision_id)} for f in e.files]}
            for e in rows
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Check IAEA pilot readiness for the current importer")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--pilot", action="store_true")
    group.add_argument("--hierarchy", action="store_true", help="Report the verified ISBN subset in IAEA order")
    parser.add_argument("--policy", type=Path, default=POLICY)
    args = parser.parse_args()
    database = ServiceDatabase(SecretStr(os.environ["ESKU_SOURCE_DSN"]))
    print(json.dumps(pilot_report(database, Priorities.load(args.policy), active=args.hierarchy), indent=2))


if __name__ == "__main__":
    main()
