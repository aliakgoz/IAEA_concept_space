"""Import a reviewed citation batch or search the public catalogue without fetching source files."""

import argparse
import json
import os
from pathlib import Path

from psycopg import Connection
from pydantic import SecretStr

from core.knowledge_model.bibliography import Citation, read_citations
from core.knowledge_model.source import SourceIntegrityError
from infrastructure.postgresql.records import insert_record
from infrastructure.postgresql.services import Service, ServiceDatabase

IAEA_BATCH = Path(__file__).resolve().parents[1] / "data" / "iaea" / "publications.jsonl"
IAEA_HOSTS = frozenset({"www-pub.iaea.org", "pub.iaea.org", "gnssn.iaea.org", "nucleus.iaea.org"})


def pilot() -> tuple[Citation, ...]:
    with IAEA_BATCH.open("rb") as stream:
        return read_citations(stream, allowed_hosts=IAEA_HOSTS)


def register(connection: Connection, rows: tuple[Citation, ...]) -> int:
    with connection.transaction():
        return sum(insert_record(connection, "public_citation", row) for row in sorted(rows, key=lambda r: r.id))


def search(connection: Connection, term: str, limit: int = 50) -> tuple[Citation, ...]:
    if not term.strip() or len(term) > 256 or not 1 <= limit <= 500:
        raise ValueError("Use a nonempty search term and a limit between 1 and 500")
    rows = connection.execute(
        """SELECT id, record::text FROM esku.public_citation
           WHERE strpos(lower(concat_ws(' ', record->>'code', record->>'title',
                                     record->>'series', isbn)), lower(%s)) > 0
           ORDER BY record->>'code', isbn LIMIT %s""", (term.strip(), limit),
    )
    result = []
    for identity, payload in rows:
        citation = Citation.model_validate_json(payload)
        if citation.id != identity:
            raise SourceIntegrityError("Citation identity mismatch")
        result.append(citation)
    return tuple(result)


def main() -> None:
    parser = argparse.ArgumentParser(description="Search bibliographic records or register the IAEA pilot")
    commands = parser.add_mutually_exclusive_group(required=True)
    commands.add_argument("--import-pilot", action="store_true")
    commands.add_argument("--find")
    args = parser.parse_args()
    database = ServiceDatabase(SecretStr(os.environ["ESKU_CATALOGUE_DSN"]))
    with database.connect(Service.CATALOGUE) as db:
        if args.import_pilot:
            rows = pilot()
            inserted = register(db, rows)
            result = {"citations": len(rows), "inserted": inserted, "full_texts_imported": 0}
        else:
            result = {"kind": "citation", "matches": [r.model_dump() for r in search(db, args.find)]}
    print(json.dumps(result, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
