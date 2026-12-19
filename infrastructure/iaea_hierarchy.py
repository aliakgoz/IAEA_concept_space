"""Pinned IAEA series and publication links. No network, access decisions or PDF intake."""

import argparse
import hashlib
import json
import os
import re
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Literal
from urllib.parse import unquote, urlsplit

from psycopg import Connection
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

from core.knowledge_model.bibliography import Citation
from core.knowledge_model.source import SourceIntegrityError
from infrastructure.postgresql.services import Service, ServiceDatabase
from infrastructure.publications import IAEA_BATCH, pilot, register

DIRECTORY = IAEA_BATCH.parent / "hierarchy-2026-12-18"
DIGEST = "19d4d260da12864f221b3fb04e82141fc487c2ff3c484856fa48d0645d220c96"
EXCEPTIONS = "a21c9671154f2ddf77523ceea9d3c253a1b89bcaf4247b43e88d99c1beb796e6"
ISSUER = "International Atomic Energy Agency"
STATUS = "https://nucleus.iaea.org/sites/committees/Policy%20Documents/status.pdf"
PORTAL = "https://nucleus-apps.iaea.org/nss-oui/collections/publishedcollections"
LEVELS = {
    "safety_fundamentals": 1, "requirements": 14, "safety_guides": 121,
    "security_fundamentals": 1, "recommendations": 3,
    "implementing_guides": 22, "technical_guidance": 23,
}
LANGUAGES = {"en": 185, "ar": 55, "zh": 152, "es": 96, "fr": 79, "ru": 114}


class Fixed(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Subject(Fixed):
    page: int = Field(ge=4, le=64)
    topic: str = Field(min_length=1, max_length=160)


class Collection(Fixed):
    position: int = Field(ge=1, le=213)
    id: str = Field(pattern=r"^m_[a-f0-9-]{36}__[0-9]+_[0-9]+$")
    date: date
    part: str = Field(pattern=r"^(?:(?:Section|Appendix) [IVX]+)?$")

    @property
    def url(self) -> str:
        uid = self.id.split("__", 1)[0]
        return f"https://nucleus-apps.iaea.org/nss-oui/Content/Index?CollectionId={uid}&type=PublishedCollection"


def check_url(link: str, english: bool) -> None:
    url = urlsplit(link)
    path = unquote(url.path).lower()
    if (url.scheme != "https" or url.query or url.fragment or "\\" in path or "%" in path
            or ".." in path.split("/") or not path.isprintable() or any(c.isspace() for c in link)):
        raise ValueError("Unexpected publication URL")
    if (not english and url.netloc == "www.iaea.org"
            and re.fullmatch(r"/(es|fr)/publications/[0-9]+/[a-z0-9-]+", path)):
        return
    allowed = {
        "www-pub.iaea.org": "/mtcd/publications/pdf/",
        "nucleus.iaea.org": ("/sites/committees/policy documents/complete collections of safety standards/"
                             "complete collection english/"),
    }
    if url.netloc not in allowed or not path.startswith(allowed[url.netloc]) or not path.endswith(".pdf"):
        raise ValueError("Expected a direct IAEA publication link")


class Publication(Fixed):
    code: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=512)
    year: int = Field(ge=1957, le=2026)
    level: str
    topics: tuple[Subject, ...] = Field(min_length=1)
    links: dict[str, str | None]
    portal: tuple[Collection, ...]
    isbn: str | None

    @property
    def series(self) -> str:
        return "IAEA Nuclear Security Series" if self.code.startswith("NSS ") else "IAEA Safety Standards Series"

    @model_validator(mode="after")
    def validate_sources(self):
        safety = self.level in tuple(LEVELS)[:3]
        if self.level not in LEVELS or safety == self.code.startswith("NSS "):
            raise ValueError("Invalid series or level")
        pages = [t.page for t in self.topics]
        if pages != sorted(set(pages)) or any(p not in (range(4, 50) if safety else range(53, 65)) for p in pages):
            raise ValueError("Invalid status register references")
        if "en" not in self.links or self.links.keys() - LANGUAGES.keys():
            raise ValueError("Invalid language")
        if self.code == "NSS No. 1":
            if self.links != {"en": None} or self.portal or self.isbn:
                raise ValueError("Request-only edition")
            return self
        for lang, link in self.links.items():
            if not link:
                raise ValueError("Missing publication link")
            check_url(link, lang == "en")
        expected = {""}
        if self.code == "SSG-26 (Rev. 1)":
            expected = {f"{kind} {num}" for kind in ("Section", "Appendix")
                        for num in "I II III IV V VI VII VIII".split()}
        if {v.part for v in self.portal} != expected or len(self.portal) != len(expected):
            raise ValueError("Incomplete or duplicate e-version")
        return self


class ExceptionEntry(Fixed):
    code: str
    reason: Literal["outside_series", "replaced"]
    successor: str | None
    portal: tuple[Collection]


def _read(path, digest, model):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise SourceIntegrityError("Unreviewed IAEA register change")
    return tuple(model.model_validate_json(line) for line in data.splitlines())


def hierarchy(directory: Path = DIRECTORY) -> tuple[Publication, ...]:
    rows = _read(directory / "records.jsonl", DIGEST, Publication)
    exclusions = _read(directory / "exceptions.jsonl", EXCEPTIONS, ExceptionEntry)
    codes = {r.code for r in rows}
    collections = [p for r in rows + exclusions for p in r.portal]
    order = [(tuple(LEVELS).index(r.level), r.portal[0].position if r.portal else 0) for r in rows]
    if (Counter(r.level for r in rows) != LEVELS or order != sorted(order)
            or len(codes) != len(rows) or len({r.links["en"] for r in rows}) != len(rows)
            or Counter(lang for r in rows for lang in r.links) != LANGUAGES
            or sum(len(r.topics) for r in rows) != 220
            or len({p.url for p in collections}) != 213
            or sorted(p.position for p in collections) != list(range(1, 214))
            or len({r.code for r in exclusions} - codes) != 14
            or any((r.successor in codes) != (r.reason == "replaced") for r in exclusions)):
        raise SourceIntegrityError("Invalid series or portal reconciliation")
    return rows


def citations(rows: tuple[Publication, ...]) -> tuple[Citation, ...]:
    """Reuse immutable pilot identities. Only individually verified ISBNs can enter the citation table."""
    prior = {c.code: c for c in pilot()}
    result = []
    for r in rows:
        if r.isbn is None:
            continue
        item = Citation(code=r.code, year=r.year, isbn=r.isbn, title=r.title, series=r.series,
                        publisher=ISSUER, source_url=r.links["en"])
        if r.code in prior:
            original = prior[r.code]
            if original.model_copy(update={"source_url": item.source_url}) != item:
                raise SourceIntegrityError("Conflict with reviewed edition")
            item = original
        result.append(item)
    if len(result) != 31 or len({c.id for c in result}) != len(result):
        raise SourceIntegrityError("Incomplete ISBN reconciliation")
    return tuple(result)


def register_hierarchy(db: Connection) -> dict:
    rows = hierarchy()
    verified = citations(rows)
    expected = [(i, r.code, r.model_dump(mode="json")) for i, r in enumerate(rows, 1)]
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(%s)", (int(DIGEST[:15], 16),))
        with db.cursor() as cur:
            cur.executemany(
                """INSERT INTO esku.series_register(digest, ordinal, code, record) VALUES (%s, %s, %s, %s)
                   ON CONFLICT DO NOTHING""", [(DIGEST, i, code, Jsonb(doc)) for i, code, doc in expected])
            inserted = cur.rowcount
        actual = db.execute(
            "SELECT ordinal, code, record FROM esku.series_register WHERE digest=%s ORDER BY ordinal",
            (DIGEST,)).fetchall()
        if actual != expected:
            raise SourceIntegrityError("Stored register does not match the reviewed IAEA snapshot")
        added = register(db, verified)
    return {"inserted": inserted, "citations_added": added}


def main() -> None:
    parser = argparse.ArgumentParser(description="IAEA published safety standards and nuclear security series")
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--register", action="store_true")
    actions.add_argument("--summary", action="store_true")
    actions.add_argument("--find")
    args = parser.parse_args()
    rows = hierarchy()
    result = dict(status=STATUS, portal=PORTAL, digest=DIGEST, publications=len(rows), levels=LEVELS,
                  english_pdf_links=sum(bool(r.links["en"]) for r in rows), isbn_citations=len(citations(rows)),
                  full_texts_imported=0, scope="catalogue_only")
    if args.find is not None:
        needle = args.find.strip().casefold()
        if not needle or len(needle) > 256:
            parser.error("Expected a search term of 1 to 256 characters")
        result["matches"] = [dict(r.model_dump(mode="json"), series=r.series,
                                  status_pages=[f"{STATUS}#page={t.page}" for t in r.topics],
                                  e_versions=[p.url for p in r.portal]) for r in rows if needle in
                             " ".join((r.code, r.title, str(r.year), r.isbn or "", r.series,
                                       *(t.topic for t in r.topics))).casefold()]
    if args.register:
        database = ServiceDatabase(SecretStr(os.environ["ESKU_CATALOGUE_DSN"]))
        with database.connect(Service.CATALOGUE) as db:
            result.update(register_hierarchy(db))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
