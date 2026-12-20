# Baseline audit

Date 2026-12-13. The inspected baseline is Git commit `f1c1254b6c055aadd31dfdc4037f16369ba5d6fe`. Its clean worktree contained 18 tracked files, all project documentation or control files. It had no application modules, migrations, workflow or service configuration, document corpus, or executable tests. The project introduction site is maintained separately from this repository.

The tables map the clauses reviewed in [ARCHITECTURE.md](../ARCHITECTURE.md) and [MASTER_PROMPT.md](../MASTER_PROMPT.md) to the requirements register. Task assignments, acceptance criteria and implementation evidence are in [REQUIREMENTS.md](../REQUIREMENTS.md), [TASK_QUEUE.json](../TASK_QUEUE.json) and [TRACEABILITY_MATRIX.md](../TRACEABILITY_MATRIX.md).

## Architecture coverage

| Section | Clauses reviewed | Requirements |
|---|---|---|
| 1 | Purpose, incremental discovery, semantic differences, exact evidence and initial corpus | REQ-ARCH-001, REQ-ARCH-007, REQ-SEM-003, REQ-CON-001, REQ-WFL-005, REQ-SRC-001 |
| 2 | Incremental modular operation, resources, audit, recovery, scale and continuous quality | REQ-ARCH-003, REQ-WFL-005, REQ-TKN-003, REQ-DB-004, REQ-VAL-004, REQ-PER-002, REQ-TST-002 |
| 3 | Seven layers, canonical data, derived stores, workflow and independent query budget | REQ-ARCH-003, REQ-DB-001, REQ-DB-002, REQ-WFL-001, REQ-TKN-004 |
| 4 | Format adapters and monitoring; identification, original bytes and rights; parsing, OCR, reading order, exact anchors and extraction quality; revision differences and retained citations | REQ-DOC-001, REQ-DOC-002, REQ-DOC-003, REQ-DOC-004, REQ-DOC-005, REQ-DOC-006, REQ-DOC-007, REQ-DOC-008, REQ-DB-001, REQ-KNW-002 |
| 5 | Arbitrary abstraction depth, immutable fragments, typed propositions and contextual modality | REQ-KNW-001, REQ-KNW-002, REQ-KNW-003, REQ-KNW-004, REQ-VAL-001, REQ-SEM-003 |
| 6 | Versioned dense, sparse and multi-vector embeddings, candidate retrieval, reranking, typed relations and logical properties, reciprocal entailment and applicability | REQ-SEM-001, REQ-SEM-002, REQ-SEM-003, REQ-SEM-004, REQ-SEM-005, REQ-REL-001, REQ-REL-002, REQ-REL-003 |
| 7 | Meta-ontology, concept discovery, senses, profiles, reversible operations, multiple parents, abstraction and exploratory hypotheses | REQ-KNW-001, REQ-KNW-004, REQ-CON-001, REQ-CON-002, REQ-ONT-001, REQ-ONT-002, REQ-ONT-003, REQ-ONT-004, REQ-ONT-005 |
| 8 | Acquisition and consolidation cycles, incremental reprocessing, checkpoints, order tests and bounded exploration | REQ-DOC-006, REQ-WFL-002, REQ-WFL-003, REQ-WFL-004, REQ-WFL-005, REQ-WFL-006, REQ-TST-003 |
| 9 | External memory and scoped context; four processing levels and routing; candidate bounds; budgets, deferral, caching, reconciliation and job records | REQ-AI-001, REQ-AI-002, REQ-AI-003, REQ-TKN-001, REQ-TKN-002, REQ-TKN-003, REQ-TKN-004, REQ-TKN-005, REQ-TKN-006, REQ-WFL-001, REQ-WFL-003, REQ-WFL-004, REQ-WFL-007, REQ-PER-002 |
| 10 | PostgreSQL, object storage, derived stores, outbox, before/after history, rebuild, backup and restore | REQ-DB-001, REQ-DB-002, REQ-DB-003, REQ-DB-004, REQ-DB-005 |
| 11 | Separate projection, incremental placement, alignment, layout stability and discovered regions | REQ-SPA-001, REQ-SPA-002, REQ-SPA-003, REQ-TST-003 |
| 12 | Accessible 3D and 2D navigation, encoding, zoom and rendering, concept panel, alternative views and paths with evidence | REQ-UI-001, REQ-UI-002, REQ-UI-003, REQ-UI-004, REQ-UI-005, REQ-UI-006, REQ-UI-007, REQ-SRH-002 |
| 13 | Retrieval and ranked combination, exact and inferential query types, filters, evidence and assistant uncertainty | REQ-SRH-001, REQ-SRH-002, REQ-SRH-003, REQ-SRH-004, REQ-SRH-005 |
| 14 | Exact revision and source highlights, context and comparisons, non-PDF views and stable references | REQ-SRC-001, REQ-SRC-002, REQ-SRC-003 |
| 15 | Origin and validation separation, evidence and logical checks, contradictory records, expert review and dependent results | REQ-VAL-001, REQ-VAL-002, REQ-VAL-003, REQ-VAL-004, REQ-VAL-005 |
| 16 | Real metrics and model execution records, authorized controls and concurrent operation | REQ-OPS-001, REQ-OPS-002, REQ-OPS-003, REQ-WFL-005 |
| 17 | Reference technologies, provider/model interchange, software licensing, test tools and ontology/provenance interchange | REQ-ARCH-002, REQ-AI-002, REQ-ONT-006, REQ-TST-001 |
| 18 | Host inventory, suitable CPU fallback, workload distribution, estimates and backups | REQ-ARCH-008, REQ-DB-004, REQ-PER-001, REQ-PER-002, REQ-PER-003 |
| 19 | Modular code layout and real testable increments | REQ-ARCH-003, REQ-ARCH-008, REQ-TST-001 |
| 20 | Expert-reviewed multi-domain evaluation and search, semantic, resource, spatial and recovery metrics | REQ-PER-001, REQ-TST-001, REQ-TST-002, REQ-TST-003, REQ-DB-004, REQ-VAL-003 |
| 21 | Staged delivery, test evidence, early provenance, security and budget controls | REQ-ARCH-004, REQ-ARCH-006, REQ-SEC-001, REQ-SEC-002, REQ-TKN-001, REQ-TST-001 |
| 22 | Long-term acquisition, refinement, backups, version history and resource limits | REQ-WFL-005, REQ-DB-004, REQ-DB-005, REQ-TKN-002, REQ-ARCH-004 |
| 23 | Eligible IAEA-first scope, staged expansion, reusable core and hypotheses | REQ-ARCH-001, REQ-ARCH-007, REQ-ONT-005 |
| 24 | Persistent knowledge, semantic retrieval, spatial separation, exact evidence and rollback | REQ-KNW-001, REQ-DB-003, REQ-DB-004, REQ-SRH-001, REQ-SPA-001, REQ-SRC-001, REQ-ARCH-003 |
| 25 | Open-ended knowledge structure and evidence for readiness | REQ-ARCH-001, REQ-ARCH-006, REQ-ONT-001 |
| Appendix A | Secure configuration, authentication, permissions, rights, local-only routes, audit, untrusted content, restricted actions and retention | REQ-SEC-001, REQ-SEC-002, REQ-SEC-003, REQ-SEC-004, REQ-SEC-005, REQ-SEC-006, REQ-ARCH-007 |
| Appendix B | Preserve the baseline and working code, use reviewed changes and label examples clearly | REQ-ARCH-001, REQ-ARCH-004, REQ-ARCH-005, REQ-ARCH-006, REQ-UI-001, REQ-OPS-001 |

## Master prompt coverage

| Section | Clauses reviewed | Requirements |
|---|---|---|
| 1 | Baseline and project scope, adoption checks and owner approval for material changes | REQ-ARCH-001, REQ-ARCH-002, REQ-ARCH-005, REQ-ARCH-007 |
| 2 | Complete clause audit, permanent IDs, dependencies and real evidence | REQ-ARCH-004, REQ-ARCH-008, REQ-TST-001 |
| 3 | Open-ended graph, persistent memory, projection, validation and local-first execution | REQ-ARCH-001, REQ-ARCH-003, REQ-KNW-004, REQ-AI-003, REQ-SPA-001, REQ-VAL-004 |
| 4 | Review and pin supported parts of the reference stack before adoption | REQ-ARCH-002, REQ-ARCH-003, REQ-ONT-006, REQ-TST-001 |
| 5 | Meta-ontology entities, evidence and counterevidence, context, origin and validation | REQ-KNW-001, REQ-KNW-002, REQ-KNW-003, REQ-KNW-004, REQ-REL-002, REQ-VAL-001 |
| 6 | Acquisition routes, original bytes, parsing, exact evidence and incremental revision processing | REQ-DOC-001, REQ-DOC-002, REQ-DOC-003, REQ-DOC-004, REQ-DOC-005, REQ-DOC-006, REQ-DOC-007, REQ-DOC-008, REQ-DB-001 |
| 7 | Embedding versions, candidate funnel, evidence-based relations and scope checks | REQ-SEM-001, REQ-SEM-002, REQ-SEM-003, REQ-SEM-004, REQ-SEM-005, REQ-REL-001, REQ-REL-002, REQ-REL-003 |
| 8 | Multilevel discovery, reversible ontology operations, cross-domain exploration and hypotheses | REQ-KNW-004, REQ-CON-001, REQ-CON-002, REQ-ONT-001, REQ-ONT-002, REQ-ONT-003, REQ-ONT-004, REQ-ONT-005 |
| 9 | Independent update cycles, recovery, re-evaluation, bounded jobs and order tests | REQ-WFL-003, REQ-WFL-004, REQ-WFL-005, REQ-WFL-006, REQ-TST-003 |
| 10 | Tiered processing, structured outputs, cost and privacy routing | REQ-AI-001, REQ-AI-002, REQ-SEC-003, REQ-SEC-004 |
| 11 | Permanent context, budget and time controls, cache versions, persistent deferral | REQ-AI-003, REQ-TKN-001, REQ-TKN-002, REQ-TKN-003, REQ-TKN-004, REQ-TKN-005, REQ-TKN-006 |
| 12 | Temporal pipelines, job metadata, checkpoints, failure recovery and fair scheduling | REQ-WFL-001, REQ-WFL-002, REQ-WFL-003, REQ-WFL-004, REQ-WFL-007 |
| 13 | Canonical storage, event histories, object originals, migrations, restore and index rebuild | REQ-DB-001, REQ-DB-002, REQ-DB-003, REQ-DB-004, REQ-DB-005 |
| 14 | Semantic versus visual coordinates, stable projection and automatic regions | REQ-SPA-001, REQ-SPA-002, REQ-SPA-003, REQ-TST-003 |
| 15 | Camera and navigation controls, details, semantic zoom and accessible alternative views | REQ-UI-001, REQ-UI-002, REQ-UI-003, REQ-UI-004, REQ-UI-005, REQ-UI-006, REQ-UI-007 |
| 16 | Search types, retrieval fusion, path evidence, source-backed answers and source viewers | REQ-SRH-001, REQ-SRH-002, REQ-SRH-003, REQ-SRH-004, REQ-SRH-005, REQ-SRC-001, REQ-SRC-002, REQ-SRC-003 |
| 17 | Information origin, applicability, validated corrections, conflicting records and dependents | REQ-VAL-001, REQ-VAL-002, REQ-VAL-003, REQ-VAL-004, REQ-VAL-005 |
| 18 | Untrusted content, authorization, least privilege, rights and secret handling | REQ-SEC-001, REQ-SEC-002, REQ-SEC-003, REQ-SEC-004, REQ-SEC-005, REQ-SEC-006 |
| 19 | Administration, metrics and versioned execution records | REQ-OPS-001, REQ-OPS-002, REQ-OPS-003 |
| 20 | Actual hardware, bounded scaling, test families, independent expert data and regression coverage | REQ-PER-001, REQ-PER-002, REQ-PER-003, REQ-TST-001, REQ-TST-002, REQ-TST-003 |
| 21 | Repository memory, checkpoint and exact handover | REQ-ARCH-004 |
| 22 | Preserve source data and user changes, record and authorize material changes | REQ-ARCH-005, REQ-DB-004 |
| 23 | Executable increments, English, early security and budget controls, real evidence | REQ-ARCH-003, REQ-ARCH-004, REQ-TST-001, REQ-SEC-001, REQ-TKN-001, REQ-OPS-001 |
| 24 | Full-baseline verification before readiness | REQ-ARCH-006, REQ-TST-002, REQ-TST-003 |
| 25 | Inspect host and repository, audit baseline, implement and test authorized tasks | REQ-ARCH-004, REQ-ARCH-005, REQ-ARCH-008, REQ-TST-001 |

## NROKS scope

The scope policy retains the independent NROKS identity, eligible IAEA-first coverage, ordered source expansion and a reusable ESKU core. Preserve issuer, jurisdiction, series, authority, revision and applicability. Assess collection, AI processing and redistribution separately. Apply rights to originals and derivatives. Treat as hypotheses proposed applications that need a separate assessment. See REQ-ARCH-007, REQ-DOC-003, REQ-DOC-007, REQ-SEC-003, REQ-SEC-004, REQ-VAL-005 and REQ-ONT-005. [PROJECT_SCOPE.md](../PROJECT_SCOPE.md)

## Host and dependency evidence

- The execution host is Debian 13 x86-64. The process reported nine available logical CPUs, approximately 9.7 GiB of memory and approximately 19 GiB of free workspace disk at inspection. These observations apply to the development host. No GPU device or Docker/Podman runtime was identified. No workload capacity was measured.
- Verified the source models and PostgreSQL adapter on Python 3.12.16 and PostgreSQL 17.12. The temporary PostgreSQL server ran on loopback TCP. The test run used a fresh virtual environment installed from the hash-locked requirements. [requirements.lock](../requirements.lock)
- PostgreSQL uses the PostgreSQL License. The selected Pydantic and Pytest releases use MIT. The Psycopg packages declare LGPL-3.0-only. Review bundled library terms and project distribution policy before packaging for redistribution. [PostgreSQL license](https://www.postgresql.org/about/licence/) · [Pydantic package](https://pypi.org/project/pydantic/2.13.4/) · [Psycopg package](https://pypi.org/project/psycopg/3.2.12/) · [Pytest package](https://pypi.org/project/pytest/8.4.2/)
- The working memory and disk are below the reference development estimates for the full stack. Validate capacity and compatible licenses for the remaining components when each is introduced. No original document distribution or repository software license was selected. [ARCHITECTURE.md §18](../ARCHITECTURE.md#18-hardware-and-deployment) · [KNOWN_ISSUES.md](../KNOWN_ISSUES.md)

## Gate review

TASK-000 covers the audit, scope and repository checks. REQ-ARCH-008 carries the host inventory and risk evidence. REQ-ARCH-002 retains its full compatibility, licensing and reproducibility acceptance at TASK-009, with a check before each component is pinned. This allows the source records to run before the later stacks are selected. The reference design and all prior requirement IDs remain in the baseline. The Stage 1 exit gate stays open until object storage, authorization, provenance, workflows, budgets and the other foundation acceptance checks pass. [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md) · [TASK_QUEUE.json](../TASK_QUEUE.json)
