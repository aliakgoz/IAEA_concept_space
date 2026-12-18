import json
import shutil
from collections import Counter
from urllib.parse import urlsplit
from uuid import uuid4

import psycopg
import pytest
from psycopg import errors

from core.knowledge_model.source import SourceIntegrityError
from infrastructure.iaea_hierarchy import (
    DIRECTORY, LANGUAGES, Publication, citations, hierarchy, register_hierarchy,
)
from infrastructure.pdf_batch import BatchItem, Status, import_batch, pilot_report
from infrastructure.postgresql.services import Service
from infrastructure.publications import pilot, register
from scripts import refresh_discovery


def test_iaea_published_only_hierarchy():
    rows = hierarchy()
    assert Counter(r.series for r in rows) == {
        "IAEA Safety Standards Series": 136, "IAEA Nuclear Security Series": 49,
    }
    assert [r.code for r in rows[:15]] == [
        "SF-1", "GSR Part 1 (Rev. 1)", "GSR Part 2", "GSR Part 3", "GSR Part 4 (Rev. 1)",
        "GSR Part 5", "GSR Part 6", "GSR Part 7", "SSR-1", "SSR-2/1 (Rev. 1)",
        "SSR-2/2 (Rev. 1)", "SSR-3", "SSR-4", "SSR-5", "SSR-6 (Rev. 2)",
    ]
    assert [r.code for r in rows[136:140]] == ["NSS No. 20", "NSS No. 13", "NSS No. 14", "NSS No. 15"]
    assert all(r.isbn for r in rows[:15] + rows[136:140])
    assert len(citations(rows)) == 29
    codes = {r.code: r for r in rows}
    assert {"GSG-20", "NSS No. 48-T", "GS-G-3.5"} <= codes.keys()
    assert not {"GS-G-3.1", "NSS No. 4", "NSS No. 16", "TECDOC No. 1801"} & codes.keys()
    assert len(codes["SSG-26 (Rev. 1)"].portal) == 16
    assert sum(len(r.portal) for r in rows) == 199
    assert sum(len(r.topics) - 1 for r in rows) == 35
    assert codes["NSS No. 1"].topics[0].page == 59
    assert [r.code for r in rows if r.links["en"] is None] == ["NSS No. 1"]
    assert sum(LANGUAGES.values()) == 681
    for r in rows:
        assert all(urlsplit(p.url).netloc == "nucleus-apps.iaea.org" for p in r.portal)
        assert all(urlsplit(v).netloc in {"nucleus.iaea.org", "www-pub.iaea.org", "www.iaea.org"}
                   for v in r.links.values() if v)
    with pytest.raises(SystemExit, match="retired"):
        refresh_discovery.main()


def test_only_reviewed_iaea_paths_and_editions(tmp_path):
    directory = tmp_path / "copy"
    shutil.copytree(DIRECTORY, directory)
    first = hierarchy(directory)[0]
    path = directory / "records.jsonl"
    path.write_bytes(path.read_bytes().replace(b"SF-1", b"SF-2"))
    with pytest.raises(SourceIntegrityError):
        hierarchy(directory)
    link = first.links["en"]
    for invalid in (link.replace("https:", "http:"), link.replace("iaea.org", "iaea.org.example"),
                    link.replace("nucleus", "guest@nucleus"), link.replace("SF-1", "%2e%2e/SF-1"),
                    link + "?redirect=example", "https://example.org/a.pdf", None):
        data = first.model_dump(mode="json")
        data["links"]["en"] = invalid
        with pytest.raises(ValueError):
            Publication.model_validate_json(json.dumps(data))
    request = next(r for r in hierarchy() if r.code == "NSS No. 1").model_dump(mode="json")
    request["links"]["en"] = link
    with pytest.raises(ValueError, match="Request-only"):
        Publication.model_validate_json(json.dumps(request))


def test_hierarchy_replay_and_order_never_authorize_intake(source_database, service_factory):
    _, catalogue = service_factory(Service.CATALOGUE)
    _, importer = service_factory(Service.SOURCE)
    verified = citations(hierarchy())
    with catalogue.connect(Service.CATALOGUE) as db:
        assert register(db, pilot()) == 18
        assert register_hierarchy(db) == {"inserted": 185, "citations_added": 12}
        assert register_hierarchy(db) == {"inserted": 0, "citations_added": 0}
        for statement in ("DELETE FROM esku.series_register", "UPDATE esku.series_register SET ordinal=7",
                          "SELECT * FROM esku.pdf_permit"):
            with pytest.raises(errors.InsufficientPrivilege):
                db.execute(statement)
    report = pilot_report(importer, active=True)
    assert report["counts"] == {"no_active_permit": 29}
    assert [r["code"] for r in report["editions"]] == [c.code for c in verified]
    batch = [BatchItem(c.id, uuid4(), lambda: pytest.fail("Opened a withheld file")) for c in reversed(verified)]
    outcomes = import_batch(importer, None, batch)
    assert [o.citation_id for o in outcomes] == [c.id for c in verified]
    assert all(o.status == Status.WITHHELD for o in outcomes)
    with psycopg.connect(source_database, autocommit=True) as admin:
        for table, n in (("series_register", 185), ("public_citation", 30), ("pdf_permit", 0),
                         ("source_revision", 0), ("knowledge_atom", 0), ("outbox_event", 0)):
            assert admin.execute(f"SELECT count(*) FROM esku.{table}").fetchone() == (n,)
        admin.execute("DELETE FROM esku.series_register WHERE ordinal=2")
        admin.execute("UPDATE esku.series_register SET record=jsonb_set(record, '{year}', '2020') WHERE ordinal=1")
    with catalogue.connect(Service.CATALOGUE) as db:
        with pytest.raises(SourceIntegrityError, match="Stored register"):
            register_hierarchy(db)
        assert db.execute("SELECT count(*) FROM esku.series_register").fetchone() == (184,)
