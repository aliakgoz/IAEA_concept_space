# Session handover

## Checkpoint 2026-12-16

TASK-000 completed on the audit of architecture 1.1. TASK-001-A added source records, the initial PostgreSQL migration and an atomic revision outbox event. The source-record code and Python dependency lock are in the implementation branch. [Baseline audit](documentation/BASELINE_AUDIT.md) · [Traceability matrix](TRACEABILITY_MATRIX.md)

TASK-001-B adds exact original storage and a PostgreSQL grant for each principal and revision. The registration path validates collection permission, preserves original bytes and commits metadata after the object write. Migration 0002 adds read grants and keeps existing records. [Source archive](documentation/SOURCE_ARCHIVE.md)

TASK-001-C1 adds migration 0003 for sections, statements, propositions, concepts and source-backed atoms. The atom repository stores evidence and concept links with each version. It checks expected versions, accepts identical request retries and writes an outbox event with each committed version. Restoration creates a new version with the earlier evidence, model reference and validation state. [Canonical knowledge records](documentation/KNOWLEDGE_RECORDS.md)

TASK-001-C2 adds migration 0004 for relationship versions, inference dependencies, model executions and visual map snapshots. References pin exact atom or relationship versions and keep source evidence traceable. The migration retains legacy atom history and allows an atom to identify the matching model execution. [Canonical knowledge records](documentation/KNOWLEDGE_RECORDS.md)

TASK-001-D adds migration 0005 for verification jobs and external budget reservations. The workflow verifies access and exact original bytes and retains its receipt. The ledger requires an explicit budget and commits each dispatch claim once. Model observations use the reservation ID to reconcile the hold. [Durable jobs and external budgets](documentation/DURABLE_JOBS.md)

TASK-001-E adds migration 0006 for authenticated service profiles and migration 0007 for index replay. PostgreSQL remains the authority for delivery receipts and sparse concept coordinates. The local runner exercises all six services with temporary credentials. [Foundation checks](documentation/FOUNDATION_CHECKS.md)

## Next actions

1. Read the project instructions, baseline and control files. Inspect the current branch. Reproduce the full check with `python scripts/check_foundation.py` using the documented binaries.
2. Start TASK-001-F. Extend the existing immutable relationship versions with auditable change requests, prior references, actor, reason and restoration. Preserve historical IDs. Test concurrent edits, backward migration, failure recovery, exact evidence, inference dependencies and graph replay.
3. Connect the local runner to continuous integration with a reviewed service setup and no paid model calls. Track binary provenance, the MinIO maintenance risk and actual runner results. Retain the requirement for a later Compose and production review.
4. Recheck every Stage 1 row. Keep incomplete evidence for richer parser and model input protection, verified extraction, display and per-user derived access in the register. Keep source collection disabled until applicable rights are confirmed.

## Retained verification

- Installed `requirements.lock` with hash verification into a clean Python 3.12.16 environment. Ran `python -m pytest -q` with `ESKU_TEST_POSTGRES_DSN` set to an isolated PostgreSQL 17.12 server and its native clients in `PATH`. Result 17 passed. This includes a PostgreSQL dump and restore of two revisions, an exact historical anchor and their outbox events.
- Applied migration 0001 to a disposable database, registered a test source, restarted PostgreSQL and read the same document, revision, exact fragment and single outbox event. Stopped the test server after verification.
- Checked Git whitespace and preserved all 84 baseline requirement IDs. Added 11 requirements. Verified section coverage, requirement ownership and the dependency graph in `tests/test_project_records.py`.
- At TASK-001-B, installed the updated hash-locked dependencies in a clean Python 3.12.16 environment. Ran `python -m pytest -q` with PostgreSQL 17.12, MinIO on loopback, native PostgreSQL utilities and the MinIO administration client. Result 31 passed with no skips. Test startup used the MinIO loopback-address fallback described in the source archive guide. Stopped both test servers after verification.
- Confirmed an upgrade from migration 0001, one object version under concurrent writes, recovery from an unsuccessful database commit, and byte-for-byte restoration into a new bucket linked to the restored revision and grant. Verified PostgreSQL role restrictions and a real MinIO reader without write, list or delete permissions.
- At TASK-001-C1, ran the full suite with the existing hash-locked Python environment, PostgreSQL 17.12, the loopback MinIO build and both administration clients. Result 41 passed with no skips. Exercised migration of pre-existing source rows, exact links to more than one source revision, competing edits, failed event writes and native PostgreSQL backup and restore of atom versions. Stopped both test servers after verification.
- At TASK-001-C2, ran the full suite with the same local infrastructure. Result 51 passed with no skips. Tests persisted all 19 baseline relationship types, pinned inference dependencies to exact versions, validated execution provenance, rejected broken references and restored the new records from a PostgreSQL backup. Model and spatial values were test fixtures. Stopped the test servers after verification.
- At TASK-001-D, installed the updated hash-locked Python dependencies and verified the Temporal CLI 1.10.2 archive SHA-256. Ran the full local suite with PostgreSQL 17.12, loopback MinIO, Temporal Server 1.32.3 and Python SDK 1.38.0. Result 57 passed with no skips. The restart test interrupted a running activity with a temporary storage failure, restarted the Temporal server and worker, and recovered the same run. Budget tests verified zero allowance, racing requests, a single committed claim and restoration of a pending hold followed by reconciliation. The local services were stopped after verification.

- At TASK-001-E, installed all 39 locked packages with hash verification in a clean Python 3.12.16 environment. The dependency check passed. The disposable local runner scanned the working tree and current branch history with Gitleaks 8.30.1. It reported no findings. The suite passed 77 tests with no skips and stopped the services.
- Six fresh PostgreSQL SCRAM logins passed positive and negative access checks. An authenticated reader retained its revision grant in a restored database. Revocation prevented another object read. A text fixture that contained instructions and a fake tool request created no grant, job, execution or budget.
- The Temporal restart recovered the original job with a completed dependency, nondefault priority and runtime estimate. Replay survived an interrupted vector write, a lost database acknowledgment and a late commit. A fresh generation from a PostgreSQL backup reproduced the expected graph and concept coordinates while the Redis write failed. Missing collections and missing graph generations require a fresh rebuild.

The test setup is in [README.md](README.md). Corpus rights, production credentials, a distribution license and an approved external spend budget remain open. Use the public repository for code and permitted test data.
