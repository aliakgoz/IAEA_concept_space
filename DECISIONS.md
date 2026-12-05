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
