# Project state

**Current state** — Stage 0 audit complete. Stage 1 source foundation in progress. Checkpoint 2026-12-13.

- TASK-000 mapped the reference architecture, both appendices, the master prompt and NROKS scope. The audit recorded added requirements, available hardware and integration risks. [Baseline audit](documentation/BASELINE_AUDIT.md)
- TASK-001-A implements stable document, revision and fragment IDs, payload fingerprints and exact UTF-8 text anchors. PostgreSQL stores these records with a transactional revision outbox event. A repeated write of the same record makes no extra event. A conflicting payload with the same ID is rejected.
- TASK-001-B stores exact originals in an S3-compatible bucket and checks a durable grant for the requested revision before reading. The original stays keyed by SHA-256. Migration 0002 preserves existing source records and adds the restricted access lookup.
- The full local suite passed 31 tests with PostgreSQL 17.12 and a loopback-only MinIO test build. It exercised concurrent object writes, recovery from object and database failures, role restrictions and restore of both stores. [Session handover](SESSION_HANDOVER.md)
- The current scope uses self-authored test data. Service authentication, the full knowledge schema, derived indexes, Temporal jobs and the persistent budget ledger remain in TASK-001. Expert evaluation, deployment and corpus acquisition are pending.
- TASK-001-C is ready. Extend the canonical meta-ontology with sections, propositions, atoms and evidence links, and record versioned change events. [Task queue](TASK_QUEUE.json)
- Public repository [aliakgoz/IAEA_concept_space](https://github.com/aliakgoz/IAEA_concept_space). The separate project introduction site uses illustrative concept data.

Update this file after each significant change. Use verified facts and exact evidence only.
