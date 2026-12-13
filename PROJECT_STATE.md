# Project state

**Current state** — Stage 0 audit complete. Stage 1 source foundation in progress. Checkpoint 2026-12-13.

- TASK-000 mapped the reference architecture, both appendices, the master prompt and NROKS scope. The audit recorded added requirements, available hardware and integration risks. [Baseline audit](documentation/BASELINE_AUDIT.md)
- TASK-001-A implements stable document, revision and fragment IDs, payload fingerprints and exact UTF-8 text anchors. PostgreSQL stores these records with a transactional revision outbox event. A repeated write of the same record makes no extra event. A conflicting payload with the same ID is rejected.
- TASK-001-B stores exact originals in an S3-compatible bucket and checks a durable grant for the requested revision before reading. The original stays keyed by SHA-256. Migration 0002 preserves existing source records and adds the restricted access lookup.
- TASK-001-C1 adds source sections and statements, typed propositions, concepts and many-to-many atom evidence. Atom versions preserve model reference, origin and validation. Changes and reversals append snapshots and outbox events in one transaction. [Canonical knowledge records](documentation/KNOWLEDGE_RECORDS.md)
- TASK-001-C2 completes the canonical data model with directed relationship versions, inference dependencies, model executions and versioned visual maps. The PostgreSQL migration preserves the existing source and atom history. [Canonical knowledge records](documentation/KNOWLEDGE_RECORDS.md)
- TASK-001-D adds durable source verification and a PostgreSQL ledger for explicit external budgets. A Temporal workflow resumed the same run after a transient object-store failure and restart. The ledger serializes competing claims and retains unresolved reservations. [Durable jobs](documentation/DURABLE_JOBS.md)
- The full local suite passed 57 tests with PostgreSQL 17.12, loopback MinIO and Temporal Server 1.32.3. The tests cover restart, duplicate submissions, source authorization, concurrent reservations, unknown usage and backup recovery. [Session handover](SESSION_HANDOVER.md)
- TASK-001-E is ready for authenticated service roles, input boundaries, derived indexes and the rest of the Stage 1 gate. Expert evaluation, deployment and corpus acquisition are pending. Current verification uses self-authored test data. [Task queue](TASK_QUEUE.json)
- Public repository [aliakgoz/IAEA_concept_space](https://github.com/aliakgoz/IAEA_concept_space). The separate project introduction site uses illustrative concept data.

Update this file after each significant change. Use verified facts and exact evidence only.
