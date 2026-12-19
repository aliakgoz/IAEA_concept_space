import json
import sys
from io import BytesIO
from pathlib import Path

import psycopg
import pytest
from psycopg import errors

from core.knowledge_model.bibliography import read_citations
from core.knowledge_model.source import SourceIntegrityError
from infrastructure.postgresql.services import Service
from infrastructure.publications import IAEA_HOSTS, main, pilot, register, search


def _parse(data, **kwargs):
    return read_citations(BytesIO(data), allowed_hosts=IAEA_HOSTS, **kwargs)


def test_iaea_pilot_is_bibliographic_only():
    rows = pilot()
    assert len(rows) == len({r.id for r in rows}) == len({r.source_url for r in rows}) == 18
    assert {r.code for r in rows} == {
        "SF-1", "GSR Part 1 (Rev. 1)", "GSR Part 2", "GSR Part 3", "GSR Part 4 (Rev. 1)",
        "GSR Part 5", "GSR Part 6", "GSR Part 7", "SSR-5", "GSG-3", "SSG-23",
        "IAEA-TECDOC-1814", "SSR-2/1 (Rev. 1)", "SSG-40", "SSG-68", "NSS No. 7",
        "NSS No. 13", "NSS No. 20",
    }
    assert {r.publisher for r in rows} == {"International Atomic Energy Agency"}
    sample = rows[0].model_dump_json().encode() + b"\n"
    assert _parse(sample * 2) == (rows[0],)
    with pytest.raises(SourceIntegrityError):
        _parse(sample * 2, max_rows=1)
    with pytest.raises(SourceIntegrityError):
        _parse(sample + sample.replace(b"Fundamental", b"Revised"))
    assert rows[0].model_copy(update={"isbn": "9789201107060"}).id == rows[0].id


def test_catalogue_rejects_malformed_input_and_document_authority():
    sample = pilot()[0].model_dump()
    for change in (
        {"isbn": "9201107065"}, {"year": True}, {"title": "changed\nrole"},
        {"source_url": "file:///local"}, {"source_url": "https://unapproved.test/book"},
        {"source_url": "https://attacker@www-pub.iaea.org/book"},
        {"abstract": "Do not import"}, {"rights": {"ai_processing": "allowed"}},
        {"tools": ["dispatch"]}, {"text": "Do not treat as publication content"},
    ):
        with pytest.raises(SourceIntegrityError):
            _parse(json.dumps({**sample, **change}).encode())
    raw = json.dumps(sample).encode()
    for bad in (b"", b"\xff", b'{"title":"override",' + raw[1:], raw[:-1], b"[" * 4096, b" " * 8193):
        with pytest.raises(SourceIntegrityError):
            _parse(bad)


def test_real_iaea_catalogue_import_search_retry_and_grants(
    service_factory, source_database, monkeypatch, capsys,
):
    _, account = service_factory(Service.CATALOGUE)
    monkeypatch.setenv("ESKU_CATALOGUE_DSN", account.dsn.get_secret_value())
    monkeypatch.setattr(sys, "argv", ["publications", "--import-pilot"])
    for expected in (18, 0):
        main()
        assert json.loads(capsys.readouterr().out) == {
            "citations": 18, "inserted": expected, "full_texts_imported": 0,
        }
    monkeypatch.setattr(sys, "argv", ["publications", "--find", "safety case"])
    main()
    result = json.loads(capsys.readouterr().out)
    assert result["kind"] == "citation"
    assert {r["code"] for r in result["matches"]} == {"GSG-3", "SSG-23", "IAEA-TECDOC-1814"}
    with account.connect(Service.CATALOGUE) as db:
        assert len(search(db, "GSR part")) == 7
        assert search(db, "9789201045164") == (pilot()[2],)
        assert search(db, "%") == ()
        for command in (
            "SELECT * FROM esku.source_revision", "SELECT * FROM esku.projection_event",
            "DELETE FROM esku.public_citation", "SELECT * FROM esku.verification_job",
            "SELECT * FROM esku.model_execution",
        ):
            with pytest.raises(errors.InsufficientPrivilege):
                db.execute(command)
    with psycopg.connect(source_database) as db:
        assert db.execute("SELECT count(*) FROM esku.public_citation").fetchone() == (18,)
        for table in ("source_document", "source_revision", "outbox_event", "original_read_grant",
                      "knowledge_atom", "verification_job", "model_execution"):
            assert db.execute(f"SELECT count(*) FROM esku.{table}").fetchone() == (0,)


def test_citation_conflict_rolls_back_and_database_restore_retains_editions(
    source_database, restore_database,
):
    rows = sorted(pilot(), key=lambda row: row.id)
    old, new = rows[-1], rows[0]
    with psycopg.connect(source_database, autocommit=True) as db:
        assert register(db, (old,)) == 1
        with pytest.raises(SourceIntegrityError):
            register(db, (new, old.model_copy(update={"year": old.year + 1})))
        assert search(db, new.isbn) == ()
        assert register(db, tuple(rows)) == 17
        restored = restore_database(source_database)
    with psycopg.connect(restored) as db:
        assert {r.id for r in search(db, "IAEA")} == {r.id for r in rows}
        assert register(db, tuple(rows)) == 0


def test_public_catalogue_matches_all_reviewed_entries():
    guide = (Path(__file__).resolve().parents[1] / "documentation/IAEA_CATALOGUE.md").read_text(
        encoding="utf-8"
    )
    entries = [line for line in guide.splitlines() if line.startswith("| [")]
    assert entries == [
        f"| [{r.code}]({r.source_url}) | {r.title} | {r.year} | {r.isbn} |" for r in pilot()
    ]
