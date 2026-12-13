# Project state

**Current state** — Stage 0 audit complete. Stage 1 source foundation in progress. Checkpoint 2026-12-13.

- TASK-000 mapped the reference architecture, both appendices, the master prompt and NROKS scope. The audit recorded added requirements, available hardware and integration risks. [Baseline audit](documentation/BASELINE_AUDIT.md)
- TASK-001-A implements stable document, revision and fragment IDs, payload fingerprints and exact UTF-8 text anchors. PostgreSQL stores these records with a transactional revision outbox event. A repeated write of the same record makes no extra event. A conflicting payload with the same ID is rejected.
- Pytest exercised model validation, exact text retrieval by revision, concurrent registration, transaction rollback and PostgreSQL dump/restore. The audit consistency tests check requirement IDs, stage dependencies and section coverage. See the exact commands and results in [SESSION_HANDOVER.md](SESSION_HANDOVER.md).
- The current scope uses self-authored test data. Object storage and original-file restores, ACLs, service authentication, full knowledge schema, derived indexes, Temporal jobs and the persistent budget ledger remain in TASK-001. Expert evaluation, application deployment and corpus acquisition are pending.
- TASK-001-B is ready. Store verified original bytes through an S3-compatible adapter and test source access before opening the next ingest stage. [Task queue](TASK_QUEUE.json)
- Public repository [aliakgoz/IAEA_concept_space](https://github.com/aliakgoz/IAEA_concept_space). The separate project introduction site uses illustrative concept data.

Update this file after each significant change. Use verified facts and exact evidence only.
