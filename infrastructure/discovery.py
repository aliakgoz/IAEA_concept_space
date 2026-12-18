"""Public publication metadata only. There is no PDF loader or model endpoint in this module."""

import argparse
import hashlib
import json
import os
import re
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from psycopg.types.json import Jsonb
from pydantic import Field, SecretStr, field_validator

from core.knowledge_model.bibliography import Citation
from core.knowledge_model.records import Record
from core.knowledge_model.source import SourceIntegrityError
from infrastructure.postgresql.services import Service, ServiceDatabase
from infrastructure.publications import pilot

ROOT = Path(__file__).resolve().parents[1] / "data" / "iaea" / "crossref-2026-12-18"
HOSTS = {"nds.iaea.org", "www-nds.iaea.org", "www.iaea.org", "inis.iaea.org"}
SOURCE = "https://api.crossref.org/prefixes/10.61092/works"
FORMAT = "nroks-discovery/1"


def _key(isbn):
    return ("978" if len(isbn) == 10 else "") + isbn[:-1]


class Candidate(Record):
    doi: str = Field(pattern=r"^10\.61092/[a-z0-9._-]{1,200}$")
    publisher: str
    kind: str
    title: str
    year: int = Field(ge=1000, le=9999)
    landing: str
    isbn: str | None = None
    series: str | None = None
    code: str | None = None
    language: str | None = None

    @field_validator("*", mode="before")
    @classmethod
    def metadata(cls, value):
        if isinstance(value, str):
            if not value or len(value) > 1024 or not value.isprintable() or value != value.strip():
                raise ValueError("Invalid metadata")
        return value

    @field_validator("isbn")
    @classmethod
    def identifier(cls, value):
        return Citation.check_isbn(value) if value is not None else None

    @field_validator("landing")
    @classmethod
    def passive_link(cls, value):
        link = urlsplit(value)
        if (link.scheme != "https" or link.netloc not in HOSTS or link.fragment
                or any(c in value for c in ' <>"\\')):
            raise ValueError("Unrecognized publisher link")
        return value


def from_crossref(raw):
    """Map only factual fields. Do not retain summaries, bylines, references or source files."""
    if raw["prefix"] != "10.61092" or raw["member"] != "39797":
        raise ValueError("Unexpected Crossref registrant")

    def one(field):
        if field not in raw:
            return None
        value = raw[field]
        if type(value) is not list or len(value) != 1:
            raise ValueError("Review multiple identifiers or titles")
        return " ".join(value[0].split())

    return Candidate(doi=raw["DOI"].lower(), publisher=raw["publisher"], kind=raw["type"],
                     title=one("title"), year=raw["published"]["date-parts"][0][0],
                     landing=raw["resource"]["primary"]["URL"], isbn=one("ISBN"),
                     series=one("container-title"), code=one("alternative-id"),
                     language=raw.get("language"))


def canonical(row):
    return (json.dumps(row.model_dump(exclude_none=True), sort_keys=True,
                       ensure_ascii=False, separators=(",", ":")) + "\n").encode()


def freeze(directory, rows, *, observed, expected):
    by_doi = {r.doi: r for r in rows}
    if len(by_doi) != len(rows) or expected != len(rows) or not rows:
        raise SourceIntegrityError("Incomplete or duplicate DOI set")
    body = b"".join(canonical(by_doi[k]) for k in sorted(by_doi))
    info = dict(profile=FORMAT, observed=date.fromisoformat(observed).isoformat(), source=SOURCE,
                records=len(rows), sha256=hashlib.sha256(body).hexdigest())
    directory.mkdir(exist_ok=False)
    (directory / "records.jsonl").write_bytes(body)
    (directory / "manifest.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    return info


def snapshot(directory=ROOT):
    info = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    date.fromisoformat(info["observed"])
    if (set(info) != {"profile", "source", "observed", "sha256", "records"}
            or info["profile"] != FORMAT or info["source"] != SOURCE
            or type(info["records"]) is not int or info["records"] < 1):
        raise SourceIntegrityError("Invalid discovery manifest")
    checksum = hashlib.sha256()
    rows = []
    with (directory / "records.jsonl").open("rb") as stream:
        while line := stream.readline(8193):
            if len(line) > 8192 or len(rows) >= info["records"]:
                raise SourceIntegrityError("Invalid inventory bounds")
            row = Candidate.model_validate_json(line)
            if line != canonical(row) or (rows and row.doi <= rows[-1].doi):
                raise SourceIntegrityError("Unordered or noncanonical metadata")
            rows.append(row)
            checksum.update(line)
    if len(rows) != info["records"] or checksum.hexdigest() != info["sha256"]:
        raise SourceIntegrityError("Discovery fingerprint mismatch")
    return info, tuple(rows)


def inventory(rows):
    """Crosswalk the reviewed English pilot only on a unique, consistent ISBN."""
    citations = {_key(c.isbn): c for c in pilot()}
    isbn_count = Counter(_key(row.isbn) for row in rows if row.isbn)
    code_count = Counter(row.code for row in rows if row.code)
    titles = Counter((row.title.casefold(), row.year) for row in rows)
    linked = set()
    items = []
    for row in rows:
        key = _key(row.isbn) if row.isbn else None
        citation = citations.get(key)
        flags = []
        if isbn_count[key] > 1:
            flags.append("repeated_isbn")
        if row.code and code_count[row.code] > 1:
            flags.append("repeated_code")
        if titles[(row.title.casefold(), row.year)] > 1:
            flags.append("repeated_title_year")
        if row.year < 1957:
            flags.append("check_year")
        if "NRDC" in row.publisher:
            flags.append("other_publisher")
        if row.kind == "proceedings-article":
            flags.append("component")
        if citation and (isbn_count[key] != 1 or citation.title != row.title
                         or citation.year != row.year or row.language not in (None, "en")):
            flags.append("pilot_mismatch")
            citation = None
        if citation:
            linked.add(key)
        items.append(dict(**row.model_dump(), review=flags, pilot=citation.code if citation else None,
                          pilot_link=citation.source_url if citation else None,
                          edition_language="en" if citation else row.language))
    for key, c in citations.items():
        if key not in linked:
            items.append(dict(doi=None, publisher=c.publisher, title=c.title, isbn=c.isbn,
                              kind="pilot", year=c.year, series=c.series, landing=c.source_url,
                              code=c.code, pilot=c.code, pilot_link=c.source_url, language=None,
                              edition_language="en", review=[]))
    return dict(doi_count=len(rows), pilot_count=len(citations), matched=len(linked),
                combined=len(items), flags=dict(Counter(f for i in items for f in i["review"])),
                review_count=sum(bool(i["review"]) for i in items),
                items=items)


def compare(previous, current):
    a = {r.doi: r for r in previous}
    b = {r.doi: r for r in current}
    return {"new": sorted(b.keys() - a.keys()), "missing": sorted(a.keys() - b.keys()),
            "changed": sorted(k for k in a.keys() & b.keys() if a[k] != b[k])}


def register_snapshot(connection, directory=ROOT):
    """Insert an immutable batch. A repeat must match every field of every row."""
    info, rows = snapshot(directory)
    with connection.transaction():
        key = info["sha256"]
        connection.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (key,))
        put = connection.execute(
            "INSERT INTO esku.discovery_set (digest, n) VALUES (%s,%s) ON CONFLICT DO NOTHING",
            (key, len(rows)),
        ).rowcount
        if put:
            with connection.cursor() as cur:
                cur.executemany(
                    "INSERT INTO esku.discovery_record (digest, doi, record) VALUES (%s,%s,%s)",
                    [(key, r.doi, Jsonb(r.model_dump(exclude_none=True))) for r in rows],
                )
        actual = connection.execute(
            """SELECT r.doi, r.record FROM esku.discovery_record r JOIN esku.discovery_set s
               USING (digest) WHERE r.digest = %s AND s.n = %s ORDER BY r.doi COLLATE "C" """,
            (key, len(rows)),
        ).fetchall()
        if actual != [(r.doi, r.model_dump(exclude_none=True)) for r in rows]:
            raise SourceIntegrityError("Stored discovery snapshot differs")
        connection.execute(
            """INSERT INTO esku.discovery_observation (digest, observed, source, profile)
               VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
            (key, info["observed"], info["source"], info["profile"]),
        )
        return len(rows) if put else 0


def search_snapshot(connection, digest, term, limit=50):
    if type(limit) is not int or not 1 <= limit <= 500 or not 0 < len(term.strip()) <= 256:
        raise ValueError("Invalid search bounds")
    result = connection.execute(
        """SELECT doi, record FROM esku.discovery_record WHERE digest = %s AND
           strpos(lower(concat_ws(' ', doi, record->>'title', record->>'isbn',
                   record->>'code', record->>'series', record->>'publisher')), lower(%s)) > 0
           ORDER BY record->>'year' DESC, doi LIMIT %s""", (digest, term.strip(), limit))
    rows = []
    for doi, data in result:
        item = Candidate.model_validate(data)
        if item.doi != doi:
            raise SourceIntegrityError("Mismatched DOI")
        rows.append(item)
    return rows


def find_inventory(rows, term, limit=50):
    """Search the reconciled, local snapshot including the original pilot."""
    if type(limit) is not int or not 1 <= limit <= 500 or not 0 < len(term.strip()) <= 256:
        raise ValueError("Invalid search bounds")
    columns = ("doi", "isbn", "publisher", "title", "series", "code", "pilot")
    query = term.strip().casefold()
    return [item for item in inventory(rows)["items"]
            if any(query in (item[k] or "").casefold() for k in columns)][:limit]


def main():
    parser = argparse.ArgumentParser(description="Inspect, register or query public metadata")
    parser.add_argument("--directory", type=Path, default=ROOT)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--summary", action="store_true")
    mode.add_argument("--register", action="store_true")
    mode.add_argument("--find")
    mode.add_argument("--find-doi")
    mode.add_argument("--compare-with", type=Path)
    args = parser.parse_args()
    info, rows = snapshot(args.directory)
    result = dict(info)
    if args.summary:
        data = inventory(rows)
        del data["items"]
        result.update(data)
    elif args.find is not None:
        result["matches"] = find_inventory(rows, args.find)
    elif args.compare_with:
        result.update(compare(snapshot(args.compare_with)[1], rows))
    else:
        database = ServiceDatabase(SecretStr(os.environ["ESKU_CATALOGUE_DSN"]))
        with database.connect(Service.CATALOGUE) as db:
            if args.register:
                result["inserted"] = register_snapshot(db, args.directory)
            else:
                result["matches"] = [r.model_dump() for r in search_snapshot(db, info["sha256"], args.find_doi)]
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
