"""Measure authorized literal retrieval against the fixed archive test set."""

from hashlib import sha256
import json
from dataclasses import asdict
from uuid import UUID

from core.knowledge_model.source import SourceIntegrityError
from core.source_traceability.archive import OriginalStore
from evaluation.retrieval_reference import CITATION, DOCUMENT, ORIGINAL, QUERIES, RIGHTS, VERSION
from infrastructure.pdf_import import read_pdf
from infrastructure.pdf_search import search_pdf
from infrastructure.postgresql.services import ServiceDatabase

LIMIT = 5


def query_digest() -> str:
    encoded = json.dumps([asdict(q) for q in QUERIES], separators=(",", ":"), sort_keys=True)
    return sha256(encoded.encode("utf-8")).hexdigest()


def measure(
    reader: ServiceDatabase, originals: OriginalStore, revision_id: UUID,
    *, numeric_boundaries: bool = True,
) -> dict:
    source = read_pdf(reader, originals, revision_id)
    revision = source.revision
    if (revision.document_id != DOCUMENT.id or source.layout.citation_id != CITATION.id
            or revision.original != ORIGINAL or revision.edition_key != VERSION or revision.rights != RIGHTS):
        raise SourceIntegrityError("Expected the exact development fixture and rights")
    rows = []
    for query in QUERIES:
        result = search_pdf(reader, originals, revision_id, query.phrase, number=query.number,
                            limit=LIMIT, numeric_boundaries=numeric_boundaries)
        if result.history.state != "unlinked":
            raise SourceIntegrityError("Benchmark edition history has changed")
        actual = []
        for passage in result.passages:
            if not passage.matched_lines or not passage.number:
                raise SourceIntegrityError("Missing benchmark evidence")
            for line in passage.matched_lines:
                if source.locate(line.statement.id) != line:
                    raise SourceIntegrityError("Incorrect evidence location")
            actual.append(passage.number)
        rows.append({
            "id": query.key, "group": query.group, "expected": list(query.expected), "returned": actual,
            "correct": len(set(actual).intersection(query.expected)), "more": result.more,
        })
    return {
        "dataset": VERSION, "method": "literal/2" if numeric_boundaries else "literal/1",
        "limit": LIMIT, "query_sha256": query_digest(),
        "pdf_sha256": ORIGINAL.sha256, "revision": str(revision_id), "citation": str(CITATION.id),
        "metrics": {
            "positive_queries": sum(bool(r["expected"]) for r in rows),
            "missed_queries": sum(bool(r["expected"]) and not r["correct"] for r in rows),
            "abstention_queries": sum(not r["expected"] for r in rows),
            "false_answers": sum(not r["expected"] and bool(r["returned"]) for r in rows),
            "expected_passages": sum(len(r["expected"]) for r in rows),
            "returned_passages": sum(len(r["returned"]) for r in rows),
            "correct_passages": sum(r["correct"] for r in rows),
        },
        "cases": rows,
    }
