import os
import shutil
import subprocess
from datetime import date
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from core.knowledge_model.source import (
    OriginalContent,
    Permission,
    PlainTextSource,
    SourceDocument,
    SourceRevision,
    SourceRights,
)


@pytest.fixture
def document():
    return SourceDocument(key="example.test:reading-room")


@pytest.fixture
def original():
    return "Café 📚\r\nKaynak metin.\r\nKaynak metin.\r\n".encode("utf-8")


@pytest.fixture
def make_source(document):
    def make(original: bytes, edition_key: str = "first") -> PlainTextSource:
        revision = SourceRevision(
            document_id=document.id,
            edition_key=edition_key,
            original=OriginalContent.from_bytes(original),
            title="Example reading room guide",
            media_type="text/plain",
            publisher="Example Publisher",
            authors=("Test author",),
            publication_date=date(2026, 12, 13),
            source_url="https://example.test/reading-room",
            language="tr",
            applicability="Test fixture only",
            rights=SourceRights(
                collection=Permission.ALLOWED,
                ai_processing=Permission.PROHIBITED,
                redistribution=Permission.ALLOWED,
                basis="Text authored for this test",
            ),
        )
        return PlainTextSource(revision, original)

    return make


@pytest.fixture
def source(make_source, original):
    return make_source(original)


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
def source_migrations():
    directory = Path(__file__).resolve().parents[1] / "infrastructure/postgresql/migrations"
    return tuple(path.read_text(encoding="utf-8") for path in sorted(directory.glob("*.sql")))


@pytest.fixture
def source_database(create_database, source_migrations):
    dsn = create_database()
    with psycopg.connect(dsn, autocommit=True) as connection:
        for migration in source_migrations:
            connection.execute(migration)
    return dsn


def _postgres_client_env(dsn):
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
def restore_database(create_database):
    pg_dump = shutil.which("pg_dump")
    psql = shutil.which("psql")
    if not pg_dump or not psql:
        pytest.skip("Install pg_dump and psql to test backup and restore")

    def restore(source_dsn):
        restored_dsn = create_database()
        dump = subprocess.run(
            [pg_dump, "--no-password", "--no-owner"],
            env=_postgres_client_env(source_dsn),
            capture_output=True,
            check=True,
            timeout=30,
        )
        subprocess.run(
            [psql, "--no-password", "--no-psqlrc", "--set=ON_ERROR_STOP=1", "--single-transaction", "--file=-"],
            env=_postgres_client_env(restored_dsn),
            input=dump.stdout,
            capture_output=True,
            check=True,
            timeout=30,
        )
        return restored_dsn

    return restore
