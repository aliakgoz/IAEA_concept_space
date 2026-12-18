# Evaluation and acceptance plan

The [digital PDF development check](../documentation/PDF_READING.md#development-check) measures order and evidence on a self-authored sheet. Independent corpus evaluation remains open. The evaluation dataset must contain expert-reviewed examples from different nuclear and radiation disciplines, source revisions and document types. Start with IAEA examples and add cross-organization cases when eligible sources are integrated. Test different jurisdictions, requirement modalities, applicability, source rights and false regulatory equivalence. Separate development examples from held-out test data. Preserve rights and access restrictions. Record corpus snapshot, model/prompt/config versions, test commands, environment, sample counts and uncertainty. Establish quantitative thresholds before acceptance with the project owner; do not invent achieved values.

| Test family | Acceptance evidence required |
|---|---|
| Document import | Real supported files, duplicates, OCR where required, reading order and source coordinates |
| Structured evidence | [Development fixtures](../documentation/STRUCTURE.md) cover two drawing orders, three section levels, page-spanning tables, note targets, figures, equations, references and twelve non-PDF anchors. Retain ambiguous examples and validate on a separate permitted set. |
| Batch import | [Priority, grant isolation, mixed input and restart checks](../documentation/PDF_BATCH.md#verification-on-2026-12-17). Repeat on uploads, directories and authorized external monitoring before accepting those routes. |
| Revision control | [Digital PDF regression](../documentation/PDF_REVISIONS.md#development-evidence-on-2026-12-18) covers retained evidence, changed obligations, scope, dependent versions and historical retrieval. Extend across formats. |
| Semantic equivalence | Precision/recall for paraphrases; reject false equivalence due to negation, modality, scope, quantities |
| Relationship discovery | Per-type precision/recall, direction and evidence checks; causal and transitivity safeguards |
| Ontology evolution | Create/match/merge/split/restore; stable IDs, multiple parents, aliases, reversal and dependency updates |
| Cross-domain abstraction | Expert review of meaningful shared principles; distinguish analogy from equivalence |
| Consolidation | Compare successive graph versions, redundancy, consistency, retention and order sensitivity |
| Search | [Local hybrid comparison](../documentation/SEMANTIC.md) uses separate authorized controls. [24-query development baseline](RETRIEVAL.md) for literal search. Measure precision@k, recall@k, ranking, latency and citations across exact, semantic and path queries |
| Source UI | Exact revision/page/fragment highlights; surrounding context and side-by-side comparison |
| Spatial UI | 3D navigation, focus, semantic zoom, 2D fallback, accessibility, FPS/latency, neighborhood preservation and map drift |
| Budget and routing | Context limits, reservation/reconciliation, rate limit, retry cost, queue deferral, batch and local-only routes |
| Durable workflow | Interrupted processing, restart, retries, pause/resume, idempotence, dead-letter recovery |
| Storage | Outbox consistency, replay, index rebuild, migration, backup/restore and rollback |
| Security | Authentication, ACLs on all derived records, injection and unsafe input tests, secrets and audit checks |
| Evaluation and operations | Actual telemetry, GPU/CPU/RAM/storage, throughput, token/cost per verified result, cache reuse, local share, queue duration |

Record individual test IDs and evidence in TRACEABILITY_MATRIX.md. A requirement is verified only after its acceptance evidence is available. Never mark a proposed example as measured data.
