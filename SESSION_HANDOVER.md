# Session handover

## Checkpoint 2026-12-13

TASK-000 completed on the audit of architecture 1.1. TASK-001-A added source records, the initial PostgreSQL migration and an atomic revision outbox event. The source-record code and Python dependency lock are in the implementation branch. [Baseline audit](documentation/BASELINE_AUDIT.md) · [Traceability matrix](TRACEABILITY_MATRIX.md)

## Next actions

1. Read the repository instructions and current project records. Run the tests using the setup in README.md.
2. Start TASK-001-B. Verify a compatible S3 client and test server. Store original bytes under `OriginalContent.object_key`. Verify the fingerprint on read. Define the authorized source-read path and test denial, duplicate writes and a restore with the PostgreSQL record intact.
3. Continue TASK-001-C with canonical sections, atoms and evidence links. Add guarded, versioned updates with explicit change history for mutable metadata.
4. Continue TASK-001-D with Temporal job identity and the persistent ledger. Keep external spend disabled until authorized. Complete the remaining Stage 1 gate before enabling acquisition.

## Retained verification

- Installed `requirements.lock` with hash verification into a clean Python 3.12.16 environment. Ran `python -m pytest -q` with `ESKU_TEST_POSTGRES_DSN` set to an isolated PostgreSQL 17.12 server and its native clients in `PATH`. Result 17 passed. This includes a PostgreSQL dump and restore of two revisions, an exact historical anchor and their outbox events.
- Applied migration 0001 to a disposable database, registered a test source, restarted PostgreSQL and read the same document, revision, exact fragment and single outbox event. Stopped the test server after verification.
- Checked Git whitespace and preserved all 84 baseline requirement IDs. Added 11 requirements. Verified section coverage, requirement ownership and the dependency graph in `tests/test_project_records.py`.

The test setup is in [README.md](README.md). Corpus rights, production credentials, a distribution license and an approved external spend budget remain open. Use the public repository for code and permitted test data.
