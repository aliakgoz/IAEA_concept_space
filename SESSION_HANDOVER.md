# Session handover

## Checkpoint 2026-12-13

TASK-000 completed on the audit of architecture 1.1. TASK-001-A added source records, the initial PostgreSQL migration and an atomic revision outbox event. The source-record code and Python dependency lock are in the implementation branch. [Baseline audit](documentation/BASELINE_AUDIT.md) · [Traceability matrix](TRACEABILITY_MATRIX.md)

TASK-001-B adds exact original storage and a PostgreSQL grant for each principal and revision. The registration path validates collection permission, preserves original bytes and commits metadata after the object write. Migration 0002 adds read grants and keeps existing records. [Source archive](documentation/SOURCE_ARCHIVE.md)

TASK-001-C1 adds migration 0003 for sections, statements, propositions, concepts and source-backed atoms. The atom repository stores evidence and concept links with each version. It checks expected versions, accepts identical request retries and writes an outbox event with each committed version. Restoration creates a new version with the earlier evidence, model reference and validation state. [Canonical knowledge records](documentation/KNOWLEDGE_RECORDS.md)

TASK-001-C2 adds migration 0004 for relationship versions, inference dependencies, model executions and visual map snapshots. References pin exact atom or relationship versions and keep source evidence traceable. The migration retains legacy atom history and allows an atom to identify the matching model execution. [Canonical knowledge records](documentation/KNOWLEDGE_RECORDS.md)

## Next actions

1. Read the repository instructions and current project records. Run the tests using the setup in README.md.
2. Start TASK-001-D. Verify a compatible local Temporal server and Python SDK. Persist a stable job identity and demonstrate worker restart and recovery of the same job.
3. Add the PostgreSQL budget ledger. Test a zero external allowance, concurrent reservations, retry identity and reconciliation against a recorded execution. Keep unknown outcomes reserved until reconciliation.
4. Complete TASK-001-E with authenticated service roles, derived-store rebuild checks and the rest of the Stage 1 gate before enabling acquisition.

## Retained verification

- Installed `requirements.lock` with hash verification into a clean Python 3.12.16 environment. Ran `python -m pytest -q` with `ESKU_TEST_POSTGRES_DSN` set to an isolated PostgreSQL 17.12 server and its native clients in `PATH`. Result 17 passed. This includes a PostgreSQL dump and restore of two revisions, an exact historical anchor and their outbox events.
- Applied migration 0001 to a disposable database, registered a test source, restarted PostgreSQL and read the same document, revision, exact fragment and single outbox event. Stopped the test server after verification.
- Checked Git whitespace and preserved all 84 baseline requirement IDs. Added 11 requirements. Verified section coverage, requirement ownership and the dependency graph in `tests/test_project_records.py`.
- At TASK-001-B, installed the updated hash-locked dependencies in a clean Python 3.12.16 environment. Ran `python -m pytest -q` with PostgreSQL 17.12, MinIO on loopback, native PostgreSQL utilities and the MinIO administration client. Result 31 passed with no skips. Test startup used the MinIO loopback-address fallback described in the source archive guide. Stopped both test servers after verification.
- Confirmed an upgrade from migration 0001, one object version under concurrent writes, recovery from an unsuccessful database commit, and byte-for-byte restoration into a new bucket linked to the restored revision and grant. Verified PostgreSQL role restrictions and a real MinIO reader without write, list or delete permissions.
- At TASK-001-C1, ran the full suite with the existing hash-locked Python environment, PostgreSQL 17.12, the loopback MinIO build and both administration clients. Result 41 passed with no skips. Exercised migration of pre-existing source rows, exact links to more than one source revision, competing edits, failed event writes and native PostgreSQL backup and restore of atom versions. Stopped both test servers after verification.
- At TASK-001-C2, ran the full suite with the same local infrastructure. Result 51 passed with no skips. Tests persisted all 19 baseline relationship types, pinned inference dependencies to exact versions, validated execution provenance, rejected broken references and restored the new records from a PostgreSQL backup. Model and spatial values were test fixtures. Stopped the test servers after verification.

The test setup is in [README.md](README.md). Corpus rights, production credentials, a distribution license and an approved external spend budget remain open. Use the public repository for code and permitted test data.
