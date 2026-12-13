import json
import os
import secrets
import subprocess
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from urllib.parse import quote, urlsplit, urlunsplit
from uuid import uuid4

import boto3
import psycopg
import pytest
from botocore.config import Config
from botocore.exceptions import ClientError
from psycopg import errors

from core.source_traceability.archive import SourceAccessDenied, SourceArchive
from infrastructure.object_storage.s3 import S3OriginalStore
from infrastructure.postgresql.source_repository import SourceRepository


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
def s3(s3_credentials):
    with closing(_s3_client(*s3_credentials)) as client:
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


def test_s3_concurrent_put_preserves_one_original_version(s3, create_bucket, source, original):
    bucket = create_bucket(versioned=True)
    store = S3OriginalStore(s3, bucket)
    fingerprint = source.revision.original

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(store.put, fingerprint, original)
        second = pool.submit(store.put, fingerprint, original)
        first.result(timeout=15)
        second.result(timeout=15)

    assert store.get(fingerprint) == original
    versions = s3.list_object_versions(Bucket=bucket)["Versions"]
    assert [version["Key"] for version in versions] == [fingerprint.object_key]


def test_s3_write_failure_leaves_no_canonical_revision(s3, source_database, document, source, original):
    store = S3OriginalStore(s3, f"esku-absent-{uuid4().hex}")
    with psycopg.connect(source_database, autocommit=True) as connection:
        repository = SourceRepository(connection)
        with pytest.raises(ClientError, match="NoSuchBucket"):
            SourceArchive(repository, store).register_text_source(
                document, source.revision, original, [(0, 8)]
            )
        assert repository.get_revision(source.revision.id) is None
        assert connection.execute("SELECT count(*) FROM esku.outbox_event").fetchone() == (0,)


def test_archive_can_retry_after_database_failure(
    s3, create_bucket, source_database, document, source, original
):
    bucket = create_bucket(versioned=True)
    store = S3OriginalStore(s3, bucket)
    with psycopg.connect(source_database, autocommit=True) as connection:
        repository = SourceRepository(connection)
        archive = SourceArchive(repository, store)
        connection.execute(
            """
            ALTER TABLE esku.outbox_event ADD CONSTRAINT reject_test_event
            CHECK (event_type <> 'source_revision_registered')
            """
        )
        with pytest.raises(errors.CheckViolation, match="reject_test_event"):
            archive.register_text_source(document, source.revision, original)
        assert repository.get_revision(source.revision.id) is None
        assert store.get(source.revision.original) == original

        connection.execute("ALTER TABLE esku.outbox_event DROP CONSTRAINT reject_test_event")
        archive.register_text_source(document, source.revision, original)
        assert repository.get_revision(source.revision.id) == source.revision
        assert connection.execute("SELECT count(*) FROM esku.outbox_event").fetchone() == (1,)
        assert len(s3.list_object_versions(Bucket=bucket)["Versions"]) == 1


def test_archive_restores_exact_bytes_revision_anchor_and_grant(
    s3, create_bucket, source_database, restore_database, document, source, original
):
    originals = S3OriginalStore(s3, create_bucket())
    backup = S3OriginalStore(s3, create_bucket())
    restored_originals = S3OriginalStore(s3, create_bucket())
    revision = source.revision
    reader = {"revision_id": revision.id, "principal_id": uuid4()}

    with psycopg.connect(source_database, autocommit=True) as connection:
        repository = SourceRepository(connection)
        archive = SourceArchive(repository, originals)
        (anchor,) = archive.register_text_source(document, revision, original, [(0, 8)])
        with pytest.raises(SourceAccessDenied):
            archive.read_original(**reader)
        repository.grant_original_read(**reader)
        backup.put(revision.original, archive.read_original(**reader))

    with psycopg.connect(restore_database(source_database), autocommit=True) as connection:
        repository = SourceRepository(connection)
        restored = repository.get_revision(revision.id)
        assert restored == revision
        assert repository.get_fragment(anchor.id) == anchor
        restored_originals.put(restored.original, backup.get(restored.original))
        archive = SourceArchive(repository, restored_originals)
        assert archive.read_original(**reader) == original
        with pytest.raises(SourceAccessDenied):
            archive.read_original(revision_id=revision.id, principal_id=uuid4())
        assert connection.execute(
            """
            SELECT NOT EXISTS (
                SELECT 1 FROM pg_proc AS p
                CROSS JOIN LATERAL aclexplode(COALESCE(p.proacl, acldefault('f', p.proowner))) AS a
                WHERE p.oid = 'esku.authorized_original(uuid,uuid)'::regprocedure
                  AND a.grantee = 0 AND a.privilege_type = 'EXECUTE'
            )
            """
        ).fetchone() == (True,)


def test_minio_reader_role_cannot_write_list_or_delete(
    s3_credentials, s3, create_bucket, tmp_path, source, original
):
    cli = os.environ.get("ESKU_TEST_MINIO_CLI")
    if not cli:
        pytest.skip("Set ESKU_TEST_MINIO_CLI to the MinIO administration client")

    bucket = create_bucket()
    fingerprint = source.revision.original
    S3OriginalStore(s3, bucket).put(fingerprint, original)
    endpoint, key, secret = s3_credentials
    url = urlsplit(endpoint)
    authority = f"{quote(key, safe='')}:{quote(secret, safe='')}@{url.netloc}"
    alias = urlunsplit((url.scheme, authority, url.path, "", ""))
    environment = {**os.environ, "MC_HOST_esku": alias}
    user = f"esku-reader-{uuid4().hex}"
    user_secret = secrets.token_hex(24)
    policy = tmp_path / "reader.json"
    policy.write_text(json.dumps({
        "Version": "2012-10-17",
        "Statement": [{
            "Effect": "Allow",
            "Action": "s3:GetObject",
            "Resource": f"arn:aws:s3:::{bucket}/sha256/*",
        }],
    }), encoding="utf-8")

    def administer(*command):
        subprocess.run(
            [cli, "--config-dir", str(tmp_path / "mc"), "admin", *command],
            env=environment,
            capture_output=True,
            check=True,
            timeout=15,
        )

    administer("policy", "create", "esku", user, str(policy))
    try:
        administer("user", "add", "esku", user, user_secret)
        try:
            administer("policy", "attach", "esku", user, "--user", user)
            with closing(_s3_client(endpoint, user, user_secret)) as client:
                assert S3OriginalStore(client, bucket).get(fingerprint) == original
                with pytest.raises(ClientError, match="AccessDenied"):
                    client.put_object(Bucket=bucket, Key="sha256/example", Body=b"test")
                with pytest.raises(ClientError, match="AccessDenied"):
                    client.list_objects_v2(Bucket=bucket)
                with pytest.raises(ClientError, match="AccessDenied"):
                    client.delete_object(Bucket=bucket, Key=fingerprint.object_key)
        finally:
            administer("user", "rm", "esku", user)
    finally:
        administer("policy", "rm", "esku", user)
