import os
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import psycopg
import pytest
from psycopg import errors, sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from core.knowledge_model.source import PlainTextSource, SourceIntegrityError
from infrastructure.postgresql.source_repository import SourceRepository

_MIGRATION = (
    Path(__file__).resolve().parents[1]
    / "infrastructure/postgresql/migrations/0001_source_records.sql"
)


def _client_env(dsn):
    settings = conninfo_to_dict(dsn)
    variables = {
        "dbname": "PGDATABASE",
        "host": "PGHOST",
        "hostaddr": "PGHOSTADDR",
        "port": "PGPORT",
        "user": "PGUSER",
        "password": "PGPASSWORD",
        "connect_timeout": "PGCONNECT_TIMEOUT",
        "sslmode": "PGSSLMODE",
        "service": "PGSERVICE",
    }
    return {**os.environ, **{variables[key]: value for key, value in settings.items() if key in variables}}


@pytest.fixture
def create_database():
    dsn = os.environ.get("ESKU_TEST_POSTGRES_DSN")
    if not dsn:
        pytest.skip("Set ESKU_TEST_POSTGRES_DSN to a disposable PostgreSQL server")
    with psycopg.connect(dsn, autocommit=True) as admin:
        databases = []

        def create():
            database = f"esku_test_{uuid4().hex}"
            name = sql.Identifier(database)
            admin.execute(
                sql.SQL("CREATE DATABASE {} TEMPLATE template0 ENCODING 'UTF8'").format(name)
            )
            databases.append(name)
            return make_conninfo(dsn, dbname=database)

        try:
            yield create
        finally:
            for name in databases:
                admin.execute(sql.SQL("DROP DATABASE {}").format(name))


@pytest.fixture
def source_database(create_database):
    dsn = create_database()
    with psycopg.connect(dsn, autocommit=True) as connection:
        connection.execute(_MIGRATION.read_text(encoding="utf-8"))
    return dsn


def test_postgresql_round_trip_and_historical_anchor(source_database, document, source, original, make_source):
    anchor = source.capture(0, 8)
    updated = make_source(original + b"Correction")
    with psycopg.connect(source_database, autocommit=True) as connection:
        repository = SourceRepository(connection)
        repository.register_text_source(document, source, (anchor,))
        repository.register_text_source(document, updated)

    with psycopg.connect(source_database, autocommit=True) as connection:
        repository = SourceRepository(connection)
        assert repository.get_document(document.id) == document
        assert repository.get_revision(source.revision.id) == source.revision
        assert repository.get_revision(updated.revision.id) == updated.revision
        stored = repository.get_fragment(anchor.id)
        assert stored == anchor
        assert source.resolve(stored) == "Café 📚\r\n"
        assert repository.get_revision(uuid4()) is None
        events = connection.execute(
            "SELECT revision_id, event_type FROM esku.outbox_event ORDER BY id"
        ).fetchall()
        assert events == [
            (source.revision.id, "source_revision_registered"),
            (updated.revision.id, "source_revision_registered"),
        ]


def test_postgresql_retries_are_idempotent_across_connections(source_database, document, source):
    first = source.capture(0, 8)
    second = source.capture(8, 21)
    ready = Barrier(2, timeout=10)

    def register(fragments):
        with psycopg.connect(source_database, autocommit=True) as connection:
            ready.wait()
            SourceRepository(connection).register_text_source(document, source, fragments)

    with ThreadPoolExecutor(max_workers=2) as pool:
        registrations = [pool.submit(register, order) for order in ((first, second), (second, first))]
        for registration in registrations:
            registration.result(timeout=15)

    with psycopg.connect(source_database, autocommit=True) as connection:
        repository = SourceRepository(connection)
        assert repository.get_fragment(first.id) == first
        assert repository.get_fragment(second.id) == second
        assert connection.execute("SELECT count(*) FROM esku.source_document").fetchone() == (1,)
        assert connection.execute("SELECT count(*) FROM esku.source_revision").fetchone() == (1,)
        assert connection.execute("SELECT count(*) FROM esku.plain_text_fragment").fetchone() == (2,)
        assert connection.execute("SELECT count(*) FROM esku.outbox_event").fetchone() == (1,)


def test_postgresql_rejects_conflicting_revision_metadata(source_database, document, source, original):
    revised_metadata = source.revision.model_copy(update={"title": "Changed without new issuance"})
    assert revised_metadata.id == source.revision.id
    with psycopg.connect(source_database, autocommit=True) as connection:
        repository = SourceRepository(connection)
        repository.register_text_source(document, source)
        with pytest.raises(SourceIntegrityError, match="Conflicting canonical record"):
            repository.register_text_source(document, PlainTextSource(revised_metadata, original))
        assert repository.get_revision(source.revision.id) == source.revision
        assert connection.execute("SELECT count(*) FROM esku.outbox_event").fetchone() == (1,)


def test_postgresql_rolls_back_the_source_when_the_event_write_fails(source_database, document, source):
    anchor = source.capture(0, 8)
    with psycopg.connect(source_database, autocommit=True) as connection:
        connection.execute(
            """
            ALTER TABLE esku.outbox_event ADD CONSTRAINT reject_test_event
            CHECK (event_type <> 'source_revision_registered')
            """
        )
        repository = SourceRepository(connection)
        with pytest.raises(errors.CheckViolation, match="reject_test_event"):
            repository.register_text_source(document, source, (anchor,))
        assert repository.get_document(document.id) is None
        assert repository.get_revision(source.revision.id) is None
        assert repository.get_fragment(anchor.id) is None
        assert connection.execute("SELECT count(*) FROM esku.outbox_event").fetchone() == (0,)


def test_postgresql_dump_and_restore_keep_provenance(
    source_database, create_database, document, source, original, make_source
):
    pg_dump = shutil.which("pg_dump")
    psql = shutil.which("psql")
    if not pg_dump or not psql:
        pytest.skip("Install pg_dump and psql to test backup and restore")

    anchor = source.capture(0, 8)
    updated = make_source(original + b"Correction")
    with psycopg.connect(source_database, autocommit=True) as connection:
        repository = SourceRepository(connection)
        repository.register_text_source(document, source, (anchor,))
        repository.register_text_source(document, updated)

    restored_dsn = create_database()
    dump = subprocess.run(
        [pg_dump, "--no-password", "--no-owner", "--no-acl"],
        env=_client_env(source_database),
        capture_output=True,
        check=True,
        timeout=30,
    )
    subprocess.run(
        [psql, "--no-password", "--no-psqlrc", "--set=ON_ERROR_STOP=1", "--single-transaction", "--file=-"],
        env=_client_env(restored_dsn),
        input=dump.stdout,
        capture_output=True,
        check=True,
        timeout=30,
    )
    with psycopg.connect(restored_dsn, autocommit=True) as connection:
        repository = SourceRepository(connection)
        assert repository.get_document(document.id) == document
        assert repository.get_revision(source.revision.id) == source.revision
        assert repository.get_revision(updated.revision.id) == updated.revision
        assert source.resolve(repository.get_fragment(anchor.id)) == anchor.text
        assert connection.execute("SELECT count(*) FROM esku.outbox_event").fetchone() == (2,)
