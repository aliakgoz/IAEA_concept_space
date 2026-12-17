# Authenticated services and index recovery

## Run the local checks

Use a disposable, single-user Linux environment. Install the hash-locked Python dependencies from the [README](../README.md). Use the local test binaries in the table below. Put `initdb`, `postgres`, `pg_dump`, `psql`, `minio`, `minio-client`, `temporal`, `java`, `qdrant`, `redis-server`, `openssl` and `gitleaks` in PATH. Set `ESKU_NEO4J_DIST` to the root of an unpacked Neo4j Community distribution. Use an unprivileged account.

```sh
python scripts/check_foundation.py
```

The command scans the working directory and current Git history with Gitleaks. It creates private test data directories, temporary credentials and local TCP listeners. The Temporal test starts and restarts its own development server. The runner checks the Pytest report for skips and stops its local processes on exit. It uses an isolated PostgreSQL cluster, a new bucket store, a separate copy of Neo4j executables, a temporary TLS certificate for Qdrant and a password-protected Redis instance. The Neo4j administration utility takes a temporary password as a command argument. Use a dedicated test host. Never pass production credentials or data to this runner.

| Local component | Verified build | Review |
|---|---|---|
| Python and PostgreSQL | Python 3.12.16 and PostgreSQL 17.12 | [Locked dependencies](../requirements.lock), [baseline review](BASELINE_AUDIT.md) |
| MinIO and Temporal | MinIO 2025-10-15 development build, Temporal CLI 1.10.2 with Server 1.32.3 | [Loopback build restriction and archive status](SOURCE_ARCHIVE.md), [workflow setup](DURABLE_JOBS.md) |
| Neo4j | Community 5.26.35 on OpenJDK 21, Python driver 6.4.1 | The distribution includes the GPLv3 notice. The driver declares Apache-2.0 and Python-2.0. [Database requirements](https://neo4j.com/docs/operations-manual/5/installation/requirements/), [driver](https://pypi.org/project/neo4j/6.4.1/) |
| Qdrant | Server 1.20.4 Linux x86-64 musl build, client 1.20.1 | Apache-2.0. The GNU build required a newer glibc on this test host. [Server](https://github.com/qdrant/qdrant/releases/tag/v1.20.4), [client](https://pypi.org/project/qdrant-client/1.20.1/) |
| Redis | Redis 8.12.2 compiled with libc, Python client 8.2.1 | Review the [server license choices](https://redis.io/legal/licenses/) before deployment. The [client](https://pypi.org/project/redis/8.2.1/) declares MIT. |
| Secret scanner | Gitleaks 8.30.1 | [MIT-licensed CLI](https://github.com/gitleaks/gitleaks/releases/tag/v8.30.1) |

The SHA-256 checks used these archive fingerprints. Verify downloads against the publisher before installation.

| Archive | SHA-256 |
|---|---|
| neo4j-community-5.26.35-unix.tar.gz | `974b2233bcfe9e7527dbe9aa2e4e5bb648f84156af55d8e986b946dcbb07822b` |
| qdrant-x86_64-unknown-linux-musl.tar.gz, release v1.20.4 | `fedecfafd69993441912f779323b8a016145c05ec00feafc13ca71984c09fe38` |
| redis-8.12.2.tar.gz | `4e8d8d5d9922eff2357a1c091bf1dc88438c3cded5dd1a826b38d0a8dd667c00` |
| gitleaks_8.30.1_linux_x64.tar.gz | `551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb` |

## Continuous integration

The [Foundation workflow](../.github/workflows/foundation.yml) runs on pushes to main and the implementation branch, on other pull requests to main and by manual dispatch. A push to the active implementation branch supplies the check for its pull request. The duplicate pull request job is skipped. Inspect the push job and its test total. Any skipped test fails the integration check.

Use a clean checkout with Git history on a disposable Ubuntu 24.04 x86-64 runner. The workflow selects Python 3.12 and Java 21 and installs the build tools. It grants read access to repository contents and does not persist checkout credentials. No application secrets, publication files, deployment steps or model calls are required.

```sh
root="$(mktemp -d)/foundation"
bash scripts/ci_services.sh "$root"
bash scripts/run_ci.sh "$root"
```

The [installer](../scripts/ci_services.sh) requires a new target directory outside the checkout. It checks archive SHA-256 values, builds PostgreSQL and Redis, and builds the unmodified MinIO module with Go 1.24.8, a pinned module digest and the Go checksum database. It also installs the MinIO client, Neo4j, Qdrant, Temporal and Gitleaks. A local archive cache in `ESKU_CI_ARCHIVES` uses the same digest checks. The [runner](../scripts/run_ci.sh) installs hash-locked dependencies in a virtual environment, checks the dependency set and runs the full local command. Discard the runner after use.

[Run 49996150336](https://github.com/aliakgoz/IAEA_concept_space/actions/runs/49996150336) passed all 84 tests at commit `9478c08` with upstream MinIO. The subsequent internal review test brings the local total to 85. The restricted local host uses the [loopback test build](SOURCE_ARCHIVE.md) because it denies network interface enumeration. These tests use controlled fixtures. The Compose profile, deployment licensing, and browser tests for the future explorer remain open.

## Database access

Back up the database and original objects before an upgrade. Apply migrations 0001 through 0008 as the schema owner. Migration 0006 binds each service to a dedicated PostgreSQL login and principal UUID. Migration 0007 adds concept dimensions, extends the outbox and backfills existing concepts and relationship versions. Migration 0008 preserves prior relationship identities and adds [auditable edits and restoration](KNOWLEDGE_RECORDS.md#edit-or-restore-a-relationship). Migrate before switching the starter and worker to their service accounts. Review and retire any prior manual grants to the two-argument original lookup. The migration does not revoke existing administrator grants.

Configure [SCRAM authentication](https://www.postgresql.org/docs/17/auth-password.html) and a separate login per principal. Only the administrator calls `provision_service(admin, service, principal_id, password)` in [services.py](../infrastructure/postgresql/services.py). Supply a generated secret as a Pydantic `SecretStr`. Keep the returned login and its secret in private configuration. The provisioner refuses an existing login. PostgreSQL stores a SCRAM verifier. Disable access through PostgreSQL account management and close active connections when revoking a login.

Create `ServiceDatabase(SecretStr(dsn))` with an explicit host, database and user. Use a protected password file or secret store. The connector requires SCRAM and verified TLS by default. A test connection can specify `host=127.0.0.1 sslmode=disable`. Use the matching service in `database.connect(Service.SOURCE)` or the other operations below.

| Login purpose | Allowed operations |
|---|---|
| SOURCE | Register source metadata, text anchors, sections and statements. Append revision notices. |
| KNOWLEDGE | Insert and read knowledge records. Append atom and relationship versions as the authenticated actor. Review exact changes. |
| READER | Use `read_original` with a revision UUID and a read-only object store. Register and inspect the principal's own jobs. Bind the run ID once. |
| WORKER | Read verification requests, advance job status and look up an original for a running job. Successful completion checks the current grant and expected fingerprint. |
| BUDGET_ADMIN | Register an authorization in the principal's own name and read budgets. No counter updates or dispatch. |
| INDEXER | Read the internal projection view and record delivery receipts. Source text, execution prompts and grants are excluded. |

Use `SourceRepository.grant_original_read` and `revoke_original_read` from the trusted administration path. The reader cannot choose a principal for the lookup. The worker checks the principal of a stored job. The six service profiles have no grant to the older two-argument lookup or the reservation table. Live provider dispatch remains disabled.

A database dump includes service mappings and permissions. Back up cluster roles separately under administrator control. Ensure corresponding roles exist when restoring grants on another cluster. The restore test uses two databases in one isolated cluster. Keep the original database and objects available during migration. For rollback, stop new writers, retain all new records and restore into a separate database for reconciliation.

## Plain-text input

Pass only the supplied byte stream to the untrusted input channel in `import_plain_text`. The application supplies the approved document, revision, original fingerprint, permissions, anchors and configurable `TextLimits`. The importer bounds bytes, ranges and total captured characters, verifies UTF-8 and the digest, and preserves exact wording. It does not interpret commands, markup, URLs, permissions or model roles in the document. The tests include embedded tool instructions and oversized, truncated, invalid and overlapping input. Complex formats, external model routing and their security tests remain in later stages.

## Replay a generation

Keep all three derived services on a private test host. The local profile uses authenticated Neo4j Bolt and Redis on loopback and verifies the Qdrant HTTPS certificate. It uses dedicated test instances. No derived data is exposed to users. Configure these private settings outside Git.

| Setting | Value |
|---|---|
| ESKU_INDEXER_DSN | PostgreSQL connection string for the INDEXER login |
| ESKU_NEO4J_PORT, ESKU_NEO4J_PASSWORD | Bolt listener and password for the dedicated local Neo4j test instance |
| ESKU_QDRANT_PORT, ESKU_QDRANT_API_KEY, ESKU_QDRANT_CA | HTTPS port, private API key and trusted certificate file for 127.0.0.1 |
| ESKU_REDIS_PORT, ESKU_REDIS_PASSWORD | Local Redis listener and password |

Choose a fresh UUID for each full rebuild. Keep that UUID for incremental batches or retries.

```sh
generation="$(python -c 'import uuid; print(uuid.uuid4())')"
python -m infrastructure.index_replay --generation "$generation" --limit 100
```

Run the second command again until it reports zero deliveries. Each pass checks for earlier event IDs that committed late. PostgreSQL serializes each generation's delivery and records a receipt only after the graph and any applicable vector have been written. If either store fails, repeat the batch with the same generation. Neo4j merges the same identifiers and Qdrant upserts the same atom event. The Redis cache expires after five minutes and is optional during replay.

The graph represents revisions, concepts, atom versions, their evidence revisions, explicit concept links and directed relationship versions. Use the canonical records for scope, conditions, evidence roles and validation. Each Qdrant point uses the UUID of an immutable atom event. Its sparse coordinates indicate exact concept memberships. An atom without memberships has no point. Model embeddings, ranking quality and search remain in Stage 3. Visual coordinates are excluded.

After a store loss or database restore, rebuild with a new UUID. The runner rejects a missing Qdrant collection or an empty graph for a generation with committed receipts. Compare a fresh generation against canonical records before use. The [recovery tests](../tests/test_index_replay.py) exercise interrupted writes, late commits, missing stores, partial acknowledgment, a backup restore and Redis loss. The runtime checks do not detect all partial corruption. Continuous reconciliation, automated cutover, production database roles for each derived store and user-level access filtering remain open.
