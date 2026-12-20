import os
import shutil
import subprocess
from contextlib import closing
from datetime import date
from pathlib import Path
from uuid import uuid4

import boto3
import psycopg
import pytest
from botocore.config import Config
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
            language="en",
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


def _s3_client(endpoint, key, secret):
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=key,
        aws_secret_access_key=secret,
        region_name="us-east-1",
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


@pytest.fixture
def s3_credentials():
    endpoint = os.environ.get("ESKU_TEST_S3_ENDPOINT")
    if not endpoint:
        pytest.skip("Set ESKU_TEST_S3_ENDPOINT to a disposable S3-compatible test server")
    key = os.environ.get("ESKU_TEST_S3_ACCESS_KEY")
    secret = os.environ.get("ESKU_TEST_S3_SECRET_KEY")
    if not key or not secret:
        pytest.fail("Set both S3 test credentials explicitly")
    return endpoint, key, secret


@pytest.fixture
def s3_client_factory():
    return _s3_client


@pytest.fixture
def s3(s3_credentials, s3_client_factory):
    with closing(s3_client_factory(*s3_credentials)) as client:
        yield client


@pytest.fixture
def create_bucket(s3):
    buckets = []

    def create(*, versioned=False):
        name = f"esku-test-{uuid4().hex}"
        s3.create_bucket(Bucket=name)
        buckets.append(name)
        if versioned:
            s3.put_bucket_versioning(Bucket=name, VersioningConfiguration={"Status": "Enabled"})
        return name

    try:
        yield create
    finally:
        for name in buckets:
            objects = s3.list_object_versions(Bucket=name)
            for item in objects.get("Versions", []) + objects.get("DeleteMarkers", []):
                s3.delete_object(Bucket=name, Key=item["Key"], VersionId=item["VersionId"])
            s3.delete_bucket(Bucket=name)


@pytest.fixture
def service_factory(source_database):
    """Use fresh SCRAM logins on the disposable cluster. Keep passwords out of test output."""
    from secrets import token_urlsafe

    from pydantic import SecretStr

    from infrastructure.postgresql.services import ServiceDatabase, provision_service

    users = []

    def make(service, principal_id=None, *, database=source_database):
        user_id = principal_id or uuid4()
        secret = SecretStr(token_urlsafe(40))
        with psycopg.connect(database, autocommit=True) as admin:
            login = provision_service(admin, service, user_id, secret)
        users.append((database, sql.Identifier(login)))
        dsn = make_conninfo(database, user=login, password=secret.get_secret_value())
        return user_id, ServiceDatabase(SecretStr(dsn))

    try:
        yield make
    finally:
        for database, user in users:
            with psycopg.connect(database, autocommit=True) as admin:
                admin.execute(sql.SQL("DROP OWNED BY {}").format(user))
                admin.execute(sql.SQL("DROP ROLE {}").format(user))
