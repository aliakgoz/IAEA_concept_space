import json
from collections import Counter

import httpx
import psycopg
import pytest
from psycopg import errors

from core.knowledge_model.source import SourceIntegrityError
from infrastructure.discovery import (
    SOURCE, compare, find_inventory, freeze, from_crossref, inventory, register_snapshot,
    search_snapshot, snapshot,
)
from infrastructure.postgresql.services import Service
from scripts.refresh_discovery import refresh


def test_frozen_crossref_inventory_keeps_unreviewed_records_separate():
    info, rows = snapshot()
    assert info["sha256"] == "937a340f4a5cdcc8a3eef242fc013aee3354b7567af25510154e45215a75b7f4"
    assert info["records"] == len({r.doi for r in rows}) == 1506
    assert sum(bool(r.isbn) for r in rows) == 272
    group = inventory(rows)
    assert (group["pilot_count"], group["matched"], group["combined"]) == (18, 6, 1518)
    assert group["flags"] == {"check_year": 1, "other_publisher": 10, "component": 9,
                              "repeated_code": 14, "repeated_title_year": 12}
    assert group["review_count"] == 44
    assert Counter(r["edition_language"] for r in group["items"]) == {None: 1500, "en": 18}
    assert {r["pilot"] for r in group["items"] if r["pilot"] and r["doi"]} == {
        "SF-1", "GSR Part 2", "GSR Part 3", "GSR Part 7", "NSS No. 13", "NSS No. 20",
    }
    assert {r["pilot"] for r in find_inventory(rows, "safety case")} == {
        "GSG-3", "SSG-23", "IAEA-TECDOC-1814",
    }
    assert len(find_inventory(rows, "Leadership and Management for Safety")) == 1
    match = next(r for r in rows if r.isbn == "9201107064")
    converted = match.model_copy(update={"isbn": "9789201107060"})
    assert inventory([converted])["matched"] == 1
    assert inventory([match, converted])["matched"] == 0
    for disagree in ({"title": "Other edition"}, {"language": "es"}, {"year": 1999}):
        group = inventory([converted.model_copy(update=disagree)])
        assert group["matched"] == 0 and group["flags"]["pilot_mismatch"] == 1


def test_validated_snapshot_persists_without_creating_source_access(
        source_database, service_factory):
    _, catalogue = service_factory(Service.CATALOGUE)
    info, rows = snapshot()
    with catalogue.connect(Service.CATALOGUE) as db:
        assert register_snapshot(db) == 1506
        assert register_snapshot(db) == 0
        hits = search_snapshot(db, info["sha256"], "9789201045164")
        assert len(hits) == 1 and hits[0].doi == "10.61092/iaea.cq1k-j5z3"
        assert search_snapshot(db, "0"*64, "IAEA") == []
        for command in ("DELETE FROM esku.discovery_record", "UPDATE esku.discovery_set SET n=1",
                        "SELECT * FROM esku.pdf_permit"):
            with pytest.raises(errors.InsufficientPrivilege):
                db.execute(command)
    with psycopg.connect(source_database, autocommit=True) as db:
        assert db.execute("SELECT count(*) FROM esku.discovery_observation").fetchone() == (1,)
        for table in ("public_citation", "source_revision", "pdf_permit", "pdf_layout",
                      "knowledge_atom", "model_execution", "verification_job", "outbox_event"):
            assert db.execute(f"SELECT count(*) FROM esku.{table}").fetchone() == (0,)


def test_snapshot_restore_and_drift_detection(source_database, restore_database):
    _, rows = snapshot()
    with psycopg.connect(source_database, autocommit=True) as db:
        assert register_snapshot(db) == len(rows)
    restored = restore_database(source_database)
    with psycopg.connect(restored, autocommit=True) as db:
        assert register_snapshot(db) == 0
        db.execute("UPDATE esku.discovery_record SET record = record || %s::jsonb WHERE doi = %s",
                   (json.dumps({"year": 1500}), rows[0].doi))
        with pytest.raises(SourceIntegrityError):
            register_snapshot(db)


def _raw(n):
    return {"DOI": f"10.61092/iaea.demo-{n}", "prefix": "10.61092", "member": "39797",
            "publisher": "Test", "published": {"date-parts": [[2026]]},
            "title": [f"Development {n}"], "type": "report",
            "resource": {"primary": {"URL": f"https://www.iaea.org/publications/{n}"}},
            "abstract": "excluded", "author": [{"family": "excluded"}]}


def test_incremental_poll_uses_only_public_metadata_and_rejects_incomplete_batches(tmp_path):
    requests = []
    def answer(request):
        assert request.url.host == "api.crossref.org" and str(request.url).startswith(SOURCE+"?")
        cursor = request.url.params["cursor"]
        requests.append(cursor)
        part = [1, 2] if cursor == "*" else [3]
        return httpx.Response(200, json={"status": "ok", "message": {
            "total-results": 3, "items": [_raw(n) for n in part], "next-cursor": "opaque+/="}})
    directory = tmp_path / "new"
    with httpx.Client(transport=httpx.MockTransport(answer)) as client:
        refresh(client, directory, size=2, delay=0)
        with pytest.raises(ValueError):
            refresh(client, directory)
        with pytest.raises(ValueError, match="budget"):
            refresh(client, tmp_path/"limited", size=2, page_limit=1)
    assert requests == ["*", "opaque+/=", "*"]
    _, rows = snapshot(directory)
    assert "excluded" not in (directory / "records.jsonl").read_text()
    changed = [rows[1], rows[2].model_copy(update={"year": 2020}), from_crossref(_raw(4))]
    assert compare(rows, changed) == {"new": [changed[-1].doi], "missing": [rows[0].doi],
                                      "changed": [rows[2].doi]}
    with pytest.raises(SourceIntegrityError):
        freeze(tmp_path/"bad", [rows[0], rows[0]], observed="2026-12-18", expected=2)
    path = directory / "records.jsonl"
    path.write_bytes(path.read_bytes().replace(b"Development 1", b"Development 0"))
    with pytest.raises(SourceIntegrityError, match="fingerprint"):
        snapshot(directory)
    for change in ({"member": "other"}, {"title": ["a", "b"]}, {"ISBN": ["wrong"]},
                   {"resource": {"primary": {"URL": "https://www.iaea.org.invalid/1"}}}):
        with pytest.raises(ValueError):
            from_crossref(dict(_raw(1), **change))
    assert not (tmp_path/"limited").exists()


def test_poll_does_not_follow_redirects(tmp_path):
    def redirect(request):
        return httpx.Response(302, headers={"Location": "https://example.test"})
    with httpx.Client(transport=httpx.MockTransport(redirect)) as client:
        with pytest.raises(httpx.HTTPStatusError):
            refresh(client, tmp_path / "redirect")
