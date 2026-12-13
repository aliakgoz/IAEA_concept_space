# Architecture decision records

The following decisions originate from the proposed architecture. They are design baselines, not verified implementation results. Record any later change with date, alternatives, reason, affected requirement IDs, migration plan, approval and rollback.

| ID | Decision | Rationale / trade-off |
|---|---|---|
| ADR-001 | Domain-independent evolving ontology; IAEA initial corpus | Enables growth across disciplines; requires robust discovery and validation |
| ADR-002 | Semantic knowledge atoms with immutable source anchors | Preserves context, conditions and evidence; adds extraction and storage complexity |
| ADR-003 | PostgreSQL canonical; Neo4j/Qdrant derived; object storage original files | Rebuildability and durable knowledge; synchronization requires outbox and integrity tests |
| ADR-004 | Four-level AI routing and external memory | Controls tokens and model dependency; model selection requires evaluation |
| ADR-005 | Temporal durable workflows and budget ledger | Recovery and scheduling; operational overhead requires initial integration |
| ADR-006 | Separate high-dimensional search and stable 3D projection | Avoids visual proximity being mistaken for exact meaning; projection distortion remains |
| ADR-007 | Local-first modular application, distributed-ready | Controls costs and sensitive data; scale only with demonstrated need |
| ADR-008 | Source/inference separation, dependency tracking and expert review | Protects nuclear safety interpretation and prevents error propagation |
| ADR-009 | Stack as listed in ARCHITECTURE §17 | Reference selection; versions/licenses/compatibility remain to be verified |
| ADR-010 | Persistent repository memory and requirement traceability | Prevents scope loss between agent sessions; records require continuous maintenance |
| ADR-011 | Separate Markdown/JSON project control files | Supports independent updates and Git history; audit baseline completeness before coding |
| ADR-012 | NROKS project identity; ESKU remains its domain-independent architecture; IAEA-first nuclear and radiation corpus | Owner-approved scope clarification. Preserves all capabilities and IDs; extends source diversity within the application domain. No migration of application data is required because implementation has not started. Rollback: revert this documentation commit. |
| ADR-013 | Deterministic ESKU source IDs and immutable source records | 2026-12-13. Use UUIDv5 over the qualified document key, document ID plus issuance key and SHA-256, and revision ID plus UTF-8 text range. Stable identities support repeated imports and historical citations. A corrected byte stream gets a new revision ID even if a publisher reuses the issuance key. A different issuance with matching bytes gets its own revision ID and shares the original digest. Store the first payload for each ID and reject divergent repeats. Affects REQ-KNW-001, REQ-KNW-002, REQ-DOC-003, REQ-DOC-005 and REQ-DOC-007. No data migration is required for this initial slice. Preserve published identities in future migrations. Revert the change before adopting the schema, or retain data with a reviewed migration after adoption. |
| ADR-014 | PostgreSQL source registration and revision event use one transaction | 2026-12-13. Target PostgreSQL 17 for the first verified slice. Test the baseline SQL migration and Psycopg adapter against PostgreSQL 17.12. Keep structured source records separate from original bytes. An outbox write failure rolls back the registration. REQ-DB-001, REQ-DB-003, REQ-DB-004 and REQ-DB-005 track object storage, event delivery and history. Migration 0001 starts with an empty development database. Use a verified backup and a reviewed migration for rollback after data adoption. |
