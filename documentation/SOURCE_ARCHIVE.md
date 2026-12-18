# Original source storage and access

## Register and read

Use `SourceArchive.register_text_source` for an original in UTF-8 plain text. Supply the document, its revision, the original bytes and any half-open character ranges. Record the applicable collection permission in `SourceRights` before registration. ESKU validates the fingerprint and ranges, conditionally stores the bytes at `sha256/<digest>`, then commits the PostgreSQL records and revision event. Concurrent registration retains one object version. The same bytes can support more than one revision.

Use a private bucket. Supply a configured Boto3 S3 client to `S3OriginalStore`. The S3-compatible service must support SHA-256 checksums and conditional `PutObject` with `If-None-Match`. A writer needs `s3:PutObject` and `s3:GetObject` on the source object prefix. It uses the read permission to verify an existing object after a conditional-write conflict. A reader needs only `s3:GetObject` on that prefix. Apply local endpoints for restricted data.

An administrator grants or revokes read access through `SourceRepository.grant_original_read` and `revoke_original_read`. The grant applies to one principal and one revision. Use the authenticated `read_original` entry point in [services.py](../infrastructure/postgresql/services.py). PostgreSQL supplies the principal from the login. The service checks the grant and collection permission before reading from S3 and verifies size and SHA-256 before returning the bytes. Collection, AI processing and redistribution retain separate permission fields.

Apply migrations 0001 through 0019 as the schema owner. Use the [structured document importer](STRUCTURE.md) for DOCX, HTML and XML. Use the [PDF importer](PDF_IMPORT.md) for approved PDF files. A PDF read requires both an active file permission and a grant for that reader. The older two-argument lookup accepts an explicit principal. Keep it restricted to the administrator and trusted database functions. Use separate service logins for ingestion, reads and verification. [Service profiles and restore procedure](FOUNDATION_CHECKS.md)

## Recovery

An object write failure prevents the PostgreSQL commit. A later database failure can leave a valid unreferenced object. The next registration verifies and reuses it. Keep shared objects available for retries until a reference-aware retention policy can reconcile them.

Back up the PostgreSQL schema, records and grants and copy each original to a separate protected backup bucket. Restore database owners and access privileges for the target environment. Use the restored revision's `OriginalContent` with `S3OriginalStore.put` to restore the exact bytes from backup. Verify through `SourceArchive.read_original` using its grant. The tests restore into a new database and bucket, including the exact source anchor, read grant and restriction on public function execution.

## Run the integration tests

Install the locked Python dependencies from [README.md](../README.md). Set `ESKU_TEST_POSTGRES_DSN` to an isolated PostgreSQL server and include matching `pg_dump` and `psql` in `PATH`. Set `ESKU_TEST_S3_ACCESS_KEY` and `ESKU_TEST_S3_SECRET_KEY` to credentials for a disposable S3-compatible server. The suite uses them to create and remove test buckets. Set `ESKU_TEST_MINIO_CLI` to the path of MinIO's administration client for the separate S3 role test. That test creates and removes its own temporary user and policy.

```sh
export ESKU_TEST_POSTGRES_DSN='host=127.0.0.1 dbname=postgres port=5432 sslmode=disable require_auth=scram-sha-256'
export ESKU_TEST_S3_ENDPOINT='http://127.0.0.1:9000'
python -m pytest -q
```

The checkpoint used Boto3 1.44.23 under Apache-2.0, PostgreSQL 17.12 and a loopback-only test build of MinIO community release `RELEASE.2025-10-15T17-29-55Z` at commit `9e49d5e7a648f00e26f2246f4dc28e6b07f8c84a`. The build used loopback addresses when the test host refused interface enumeration. The upstream AGPLv3 community repository is archived. Review maintenance and deployment licensing separately before selecting a production distribution. [Boto3 package](https://pypi.org/project/boto3/1.44.23/) · [MinIO community release](https://github.com/minio/minio/releases/tag/RELEASE.2025-10-15T17-29-55Z) · [MinIO repository](https://github.com/minio/minio) · [Conditional S3 writes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html)
