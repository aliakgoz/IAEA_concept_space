"""Disposable, single-host operator drill. Accept only locally generated, trusted test dumps."""

import os
import secrets
import subprocess
from contextlib import ExitStack, contextmanager
from pathlib import Path

import boto3
import psycopg
from botocore.config import Config
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from pydantic import SecretStr

from infrastructure.portable_backup import Store, Stores, check_backup
from infrastructure.postgresql.services import ServiceDatabase
from scripts.check_foundation import run_services


def client(env):
    return boto3.client(
        "s3", region_name="us-east-1", endpoint_url=env["ESKU_TEST_S3_ENDPOINT"],
        aws_access_key_id=env["ESKU_TEST_S3_ACCESS_KEY"], aws_secret_access_key=env["ESKU_TEST_S3_SECRET_KEY"],
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"},
                      connect_timeout=2, read_timeout=20, retries={"total_max_attempts": 2}),
    )


def stores(s3):
    def create(bucket):
        s3.create_bucket(Bucket=bucket)
        s3.put_bucket_versioning(Bucket=bucket, VersioningConfiguration={"Status": "Enabled"})
        return Store(s3, bucket)

    return Stores(create("recovered-originals"), create("recovered-results"))


def cli_env(dsn):
    attrs = conninfo_to_dict(dsn)
    if attrs.get("host") != "127.0.0.1":
        raise ValueError("Only disposable local databases")
    return dict(PATH=os.environ["PATH"], PGHOST=attrs["host"], PGPORT=attrs["port"], PGUSER=attrs["user"],
                PGPASSWORD=attrs.get("password") or os.environ["PGPASSWORD"], PGDATABASE=attrs["dbname"])


def make_dump(dsn, target):
    with target.open("xb") as output:
        subprocess.run(["pg_dump", "--no-password", "--no-owner", "--schema=esku"],
                       env=cli_env(dsn), check=True, stdout=output, timeout=120)


@contextmanager
def empty_cluster(root: Path):
    root.mkdir(mode=0o700)
    with ExitStack() as stack:
        env = run_services(root, stack, storage_only=True)
        dsn = make_conninfo(env["ESKU_TEST_POSTGRES_DSN"], password=env["PGPASSWORD"])
        db = stack.enter_context(psycopg.connect(dsn, autocommit=True))
        s3 = client(env)
        stack.callback(s3.close)
        yield db, dsn, stores(s3)


def restore_dump(db, dsn, archive, approval):
    record = check_backup(archive, approval)
    assert db.execute("SELECT to_regnamespace('esku')").fetchone() == (None,)
    for role in record.state.roles:
        db.execute(sql.SQL("CREATE ROLE {} NOLOGIN NOINHERIT").format(sql.Identifier(role)))
    with (archive / "database.sql").open("rb") as stream:
        subprocess.run(["psql", "--no-password", "--no-psqlrc", "--set=ON_ERROR_STOP=1",
                        "--single-transaction", "--file=-"],
                       env=cli_env(dsn), stdin=stream, stdout=subprocess.DEVNULL, check=True, timeout=120)


def activate(db, dsn, role):
    """Use a new password and do not adopt an existing active login."""
    assert db.execute(
        """SELECT NOT (rolcanlogin OR rolsuper OR rolcreaterole OR rolcreatedb OR rolbypassrls
                       OR rolreplication OR rolinherit) FROM pg_roles WHERE rolname=%s""", (role,)
    ).fetchone() == (True,)
    password = secrets.token_urlsafe(40)
    verifier = db.pgconn.encrypt_password(password.encode(), role.encode(), b"scram-sha-256")
    db.execute(sql.SQL("ALTER ROLE {} LOGIN PASSWORD {}").format(
        sql.Identifier(role), sql.Literal(verifier.decode())))
    return ServiceDatabase(SecretStr(make_conninfo(dsn, user=role, password=password)))
