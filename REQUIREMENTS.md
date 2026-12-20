# Requirements register

IDs are permanent. The [baseline audit](documentation/BASELINE_AUDIT.md) maps the reference design and master prompt to this register. Stage dependencies are in [TASK_QUEUE.json](TASK_QUEUE.json). Code, acceptance evidence and limitations are in [TRACEABILITY_MATRIX.md](TRACEABILITY_MATRIX.md) and [KNOWN_ISSUES.md](KNOWN_ISSUES.md).

| ID | Architecture § | Stage | Requirement | Acceptance evidence | Status |
|---|---|---:|---|---|---|
| REQ-ARCH-001 | 1–3, 23–25 | 0 | Keep the system domain-independent and preserve all baseline capabilities. | Audit confirms no fixed subject restriction and maps all baseline sections. | Verified |
| REQ-ARCH-002 | 17–19 | 9 | Verify stack compatibility, licensing and hardware; pin versions and document substitutions. | Compatibility and license review plus reproducible lock files. | Partial |
| REQ-ARCH-003 | 19, 21 | 1 | Keep the core independent of UI and model providers; use modular local-first architecture. | Adapter and module boundary tests; local deployment runs. | Verified |
| REQ-KNW-001 | 5, 7.1 | 1 | Implement every meta-ontology entity with stable identifiers. | Schema and migration tests cover all entity types. | Verified |
| REQ-KNW-002 | 5.2–5.3 | 1 | Preserve original fragments and many-to-many fragment/atom/concept links. | Round-trip test with multiple sources and atoms. | Verified |
| REQ-KNW-003 | 5.3 | 1 | Preserve proposition context, modality, negation, conditions, exceptions, units and quantities. | Structured extraction and persistence regression cases. | Verified |
| REQ-KNW-004 | 5.1, 7.3 | 4 | Support multiple parents and arbitrary abstraction depth. | Graph tests with multi-parent and deep structures. | Pending |
| REQ-DB-001 | 10 | 1 | Use PostgreSQL canonical records and immutable original object storage. | Canonical and object-store round-trip checks. | Verified |
| REQ-DB-002 | 10 | 1 | Use Neo4j and Qdrant as rebuildable representations; Redis as cache only. | Rebuild derived stores from canonical records and compare. | Verified |
| REQ-DB-003 | 10 | 1 | Implement durable event history, outbox synchronization and stable cross-store IDs. | Replay and failure-injection consistency tests. | Verified |
| REQ-DB-004 | 10, 18 | 1 | Implement migrations, backups, restoration and reversible changes. | Restore and migration tests; original source integrity retained. | Verified |
| REQ-SEC-001 | App A | 1 | Keep secrets out of source and provide authentication and authorization. | Secret scanning and access control tests. | Verified |
| REQ-SEC-002 | App A | 1 | Treat document data as untrusted and protect parsing and model instructions. | Malicious document and prompt-injection regression tests. | Verified |
| REQ-SEC-003 | App A | 8 | Enforce access restrictions on sources, derived knowledge, graph, vectors, caches and model requests. | Cross-user leakage, restored grant and restricted-provider tests. | Partial |
| REQ-SEC-004 | App A | 8 | Provide audit, local-only routes, retention, deletion and rights controls. | Audit and deletion tests; licensing review. | Partial |
| REQ-DOC-001 | 4.1 | 2 | Support PDF, DOCX, HTML, XML, text and extensible input adapters. | Representative files from every supported format import. | Verified |
| REQ-DOC-002 | 4.1 | 2 | Provide upload, batch import, directory and authorized external monitoring. | Integration tests for each acquisition route. | Verified |
| REQ-DOC-003 | 4.2 | 2 | Identify duplicates with hashes and record document/revision metadata and rights. | Duplicate and metadata tests. | Verified |
| REQ-DOC-004 | 4.3 | 2 | Parse document structure, tables, figures, equations, footnotes and references; OCR when necessary. | Expert-reviewed parser fixture comparison. Verify image regions against the original editions. | Partial |
| REQ-DOC-005 | 4.3 | 2 | Store exact text, reading order, page, paragraph, coordinates, offsets and parent section. | Source anchor accuracy checks and a file-specific hold for flagged layouts. Preserve region boxes and native symbol fingerprints. | Partial |
| REQ-DOC-006 | 4.4 | 2 | Detect revision differences and reprocess affected information only. | Diff and unchanged-fragment regression tests. | Verified |
| REQ-DOC-007 | 4.4 | 2 | Preserve previous revisions and historical applicability. | Historical citation remains valid after supersession. | Verified |
| REQ-SEM-001 | 6.1 | 3 | Generate versioned dense, sparse and supported multi-vector embeddings locally by default. | Vector generation and version checks. | Verified |
| REQ-SEM-002 | 6.1–6.2 | 3 | Implement approximate retrieval, hybrid candidates and cross-encoder reranking. | Retrieval benchmark and reranking test. | Verified |
| REQ-SEM-003 | 6.3 | 3 | Use NLI and contextual checks to distinguish equivalent, contradictory and neutral statements. | Held-out paraphrase, polarity, modality and scope tests. Compare rule and model decisions on separate English examples. | Partial |
| REQ-SEM-004 | 6.1, 17 | 6 | Support embedding model migration without knowledge loss. | Dual-index migration and rollback test. | Pending |
| REQ-REL-001 | 6.2 | 4 | Support all specified directed conditional relationship types. | Schema and integration tests for each listed type. | Verified |
| REQ-REL-002 | 6.2 | 4 | Store evidence, contrary evidence, direction, scope, confidence, status and version history. | Round-trip and source-inspection tests. | Verified |
| REQ-REL-003 | 6.2–6.3 | 4 | Permit controlled new relation types and prevent unsupported transitivity and causality. | Logical property and negative inference tests. | Pending |
| REQ-CON-001 | 7.2 | 4 | Discover candidate concepts using embeddings, clustering, graph communities and LLMs. | Multi-domain expert-reviewed concept identification. | Pending |
| REQ-CON-002 | 7.2 | 4 | Keep concept profiles, aliases, senses, definitions, vectors and evidence. | Alias/homonym and profile tests. | Pending |
| REQ-ONT-001 | 7.3 | 4 | Implement create, match, extend, merge, split, abstract, relate, revise, deprecate, restore and revalidate. | Operation tests cover every lifecycle action. | Pending |
| REQ-ONT-002 | 7.3 | 4 | Keep stable IDs and redirects, reversible changes and duplicate controls. | Merge/split/restore and deep-link regression tests. | Pending |
| REQ-ONT-003 | 7.4 | 7 | Discover general principles and multiple levels of abstraction. | Expert assessment of generated generalizations. | Pending |
| REQ-ONT-004 | 7.4, 8 | 7 | Explore distant regions via objective, structural and graph similarity and controlled sampling. | Cross-domain retrieval and bounded exploration tests. | Pending |
| REQ-ONT-005 | 7.4, 23 | 7 | Label new applications as hypotheses until technical assessment. | Review and UI status tests. | Pending |
| REQ-AI-001 | 9.2, 17 | 3 | Implement deterministic, local embedding, economical LLM and advanced reasoning tiers. | Router test covers each tier and structured outputs. | Partial |
| REQ-AI-002 | 9.2, 17 | 6 | Implement interchangeable model adapters and routing by cost, privacy, complexity and quality. | Provider substitution, escalation and local-only tests. | Pending |
| REQ-AI-003 | 9.1 | 3 | Use permanent external memory and task-specific source context. | Restart and evidence retrieval tests without conversation history. Recheck source access and ordered evidence for an unresolved review. | Partial |
| REQ-TKN-001 | 9.4 | 1 | Implement basic persistent budget ledger with external spend disabled until authorized. | Unauthorized cost attempt rejected. | Verified |
| REQ-TKN-002 | 9.4 | 6 | Control provider/model/time/request/concurrency limits and billable token categories. | Limit enforcement tests for each category. | Partial |
| REQ-TKN-003 | 9.4 | 6 | Reserve and reconcile token/cost budgets atomically, including retries and uncertain outcomes. | Concurrent budget and failure tests. | Verified |
| REQ-TKN-004 | 9.4 | 6 | Separate interactive/background pools, persistent deferral, batch and local processing. | Budget exhaustion and resumption tests. | Partial |
| REQ-TKN-005 | 9.1, 9.4 | 6 | Split oversized tasks and store intermediate results without source loss. | Long-input regression and context ceiling tests. | Pending |
| REQ-TKN-006 | 9.4 | 6 | Cache by input/model/prompt/config/permissions and invalidate affected results. | Cache reuse and invalidation tests. | Pending |
| REQ-WFL-001 | 8, 9.5 | 1 | Establish Temporal durable workflow infrastructure and task identity. | Restart smoke test and duplicate prevention. | Verified |
| REQ-WFL-002 | 8, 9.5 | 6 | Implement durable workflows for all acquisition, evolution, validation, spatial, migration and index activities. | Workflow integration tests cover each pipeline. | Pending |
| REQ-WFL-003 | 9.5 | 6 | Support checkpoints, retries, cancellation, pause, resume and dead-letter recovery. | Inject lost acknowledgments and interrupted restores. Retain completed work and reject stale state. | Partial |
| REQ-WFL-004 | 9.5 | 6 | Implement priority scoring, age, budget-aware scheduling and bounded recursive jobs. | Queue simulation and starvation tests under sustainable load. | Pending |
| REQ-WFL-005 | 8, 22 | 7 | Coordinate continuous acquisition and consolidation independently; process affected records and periodic global analysis. | New and no-new-document workflows run with recoverable state. | Pending |
| REQ-WFL-006 | 8 | 7 | Keep search available during updates and test ingestion order. | Concurrent query and order-permutation tests. | Pending |
| REQ-SPA-001 | 11.1 | 5 | Separate high-dimensional search vectors from the visual 3D projection. | Search results independent of visual coordinates. | Partial |
| REQ-SPA-002 | 11.2 | 5 | Implement UMAP projection, incremental placement, anchors, alignment, versioning and global layout. | Spatial drift and map history tests. | Partial |
| REQ-SPA-003 | 11.2 | 5 | Discover knowledge regions and subregions automatically. | Multi-domain region discovery test. | Pending |
| REQ-UI-001 | 12.1 | 5 | Provide interactive 3D rotation, pan, zoom, movement, focus and smooth navigation. | Playwright interaction tests with real graph data. | Pending |
| REQ-UI-002 | 12.1 | 5 | Provide search-to-node, history, bookmarks, deep links, selections, filters, legend and full screen. | E2E navigation and state persistence tests. | Pending |
| REQ-UI-003 | 12.1, 12.5 | 5 | Provide 2D alternative and keyboard-accessible controls. | Accessibility and 2D interaction tests. | Pending |
| REQ-UI-004 | 12.2 | 5 | Encode communities, typed edges, relevance, importance and unverified links with a legend. | Visual state tests; uncertainty distinguishable. | Pending |
| REQ-UI-005 | 12.3 | 5 | Provide semantic zoom, spatial indexing, aggregation, progressive loading, instancing and culling. | LOD correctness and frame-time benchmarks. | Pending |
| REQ-UI-006 | 12.4 | 5 | Provide complete concept panel with all specified properties, evidence and history. | Panel field and source-navigation E2E tests. | Pending |
| REQ-UI-007 | 12.5 | 5 | Provide all eight alternative views and concept path navigation. | View and graph path interaction tests. | Pending |
| REQ-SRH-001 | 13 | 3 | Implement exact, semantic, concept and document search with lexical/dense/sparse/graph retrieval. | Relevance and ranking benchmark. Measure within-document and cross-document similarity, correct suggestions withheld, multiple topics, absent topics, question-to-topic and reverse ranking, unique paragraph coverage, unjudged results and answer support separately. | Partial |
| REQ-SRH-002 | 12.5, 13 | 5 | Implement relation, path and hierarchy search with applicability and per-edge evidence. | Path test with invalid inference rejection. | Pending |
| REQ-SRH-003 | 13 | 7 | Implement analogy, contradiction, gap and natural language search; preserve uncertainty. | Expert-reviewed search evaluation. | Pending |
| REQ-SRH-004 | 13 | 7 | Provide AI assistant with source citations, inference labels and missing-evidence notices. | Citation accuracy and abstention tests. | Pending |
| REQ-SRC-001 | 14 | 5 | Open exact original revisions and highlight source text, table, figure or equation. | Source coordinates and PDF.js E2E tests. | Pending |
| REQ-SRC-002 | 14 | 5 | Show surrounding context, side-by-side comparisons and non-PDF source viewers. | Viewer interaction and revision compare tests. | Pending |
| REQ-SRC-003 | 14 | 5 | Preserve stable source references and distinguish explicit from inferred links. | Ontology change and cross-reference regression tests. | Pending |
| REQ-VAL-001 | 15 | 1 | Separate information origin, validation, confidence, scope and regulatory status. | Schema and display separation tests. | Verified |
| REQ-VAL-002 | 15 | 4 | Apply deterministic schema, source, semantic and logical validation. | Positive and negative evidence tests. | Pending |
| REQ-VAL-003 | 15 | 7 | Preserve contradictions and re-evaluate dependent inferences after changes. | Contradiction and dependency invalidation tests. | Partial |
| REQ-VAL-004 | 15 | 8 | Provide expert review, uncertainty display, audit and reversible corrections. | Review workflow E2E and audit checks. | Pending |
| REQ-OPS-001 | 16 | 8 | Display actual document, knowledge, validation, queue, cost, resource and performance metrics. | Dashboard values reconcile with telemetry. | Pending |
| REQ-OPS-002 | 16 | 8 | Provide authorized administration of budgets, priorities, schedules, models and task controls. | Role and control integration tests. | Partial |
| REQ-OPS-003 | 16 | 8 | Record every AI execution with model/config, references, time, usage and cost. | Execution log and ledger reconciliation tests. | Partial |
| REQ-PER-001 | 18–20 | 9 | Benchmark processing, search, graph, model and spatial UI performance; measure actual hardware. | Reproducible benchmark report with real measurements. | Pending |
| REQ-PER-002 | 9.3, 12.3, 18 | 9 | Scale incrementally without exhaustive comparisons or rendering full graph; distribute when justified. | Load tests and capacity analysis. | Pending |
| REQ-TST-001 | 20, 21 | 1 | Set up unit, integration, regression, workflow, DB, security and E2E testing infrastructure. | CI executes applicable real tests. | Verified |
| REQ-TST-002 | 20 | 9 | Measure all specified quality, resource, search and evolution metrics with expert-reviewed multi-domain data. | Versioned evaluation report with baseline and held-out results. | Pending |
| REQ-TST-003 | 20 | 9 | Verify order independence, retention, map stability and improvement across versions. | Comparative evaluation and regression report. | Pending |
| REQ-ARCH-004 | 21, App B | 0 | Maintain persistent project memory, requirement traceability and scope preservation. | Repository audit and handover files consistent. | Verified |
| REQ-ARCH-005 | App B | 0 | Protect existing implementation and require approval for destructive/material changes. | Inventory and documented change controls. | Verified |
| REQ-ARCH-006 | 21, 25 | 9 | Verify every applicable requirement before production readiness claim. | Traceability audit and explicit approved open items. | Pending |
| REQ-ARCH-007 | PROJECT_SCOPE.md; 1, 23 | 2 | Apply the NROKS nuclear and radiation scope, IAEA-first source priorities, source rights, issuer/jurisdiction/applicability metadata and independent-project identity without restricting the ESKU core. | Test configurable source priority and rights gating, preservation of issuer and applicability metadata, and verify the independent-project notice. | Verified |
| REQ-ARCH-008 | 17–21; MASTER_PROMPT.md §25 | 0 | Inventory the starting repository, available development hardware and runtime, and risks to implementation. | Baseline commit, tracked capabilities, host observations and compatibility risks recorded and reviewed. | Verified |
| REQ-DB-005 | 10 | 1 | Keep evidence, before and after states, reason, model and validation data for knowledge changes where applicable. | Replay and reversal tests retain the change history and all applicable metadata. | Verified |
| REQ-DOC-008 | 4.3 | 2 | Record the parser and version, OCR use and extraction quality with parsed output. | A fixture retains parser metadata and quality information from parsing through retrieval. | Verified |
| REQ-DOC-009 | PROJECT_SCOPE.md, 4.2 | 2 | Use only official IAEA sources to identify, classify and order the current IAEA Safety Standards and Nuclear Security Series. | Reconcile the published catalogues by revision, retain topic and language links, reject unreviewed records and preserve rights on replay. | Verified |
| REQ-SEM-005 | 6.3; MASTER_PROMPT.md §7 | 3 | Require two-way entailment and applicability checks before proposing equivalence. Consider context before proposing contradiction. | One-way entailment and differing conditions do not produce equivalence or false contradiction. Reopen full source evidence under current grants. | Partial |
| REQ-ONT-006 | 17 | 4 | Provide RDF, OWL and SKOS interchange and W3C PROV-O provenance with stable source and knowledge references. | Export fixtures validate against the selected representations and retain IDs, evidence links and provenance. | Pending |
| REQ-SRH-005 | 13 | 5 | Combine retrieval rankings and filter results by scope, revision, source, language and validation. | Ranking and search API/UI tests verify every filter and combined results. | Pending |
| REQ-SEC-005 | App A; MASTER_PROMPT.md §18 | 3 | Keep imported text as data and stop it from authorizing tool or external actions. | Tests verify document text cannot grant permissions or trigger tool calls or external dispatch. | Partial |
| REQ-SEC-006 | App A | 1 | Default database and service roles to least privilege. | Permission tests verify that each role has only the access needed for its operations. | Verified |
| REQ-WFL-007 | 9.5; MASTER_PROMPT.md §12 | 1 | Persist job identity, context, input/output references, dependencies, resource estimates, priority, completion criteria, status and retry policy. | A restart test recovers the job and its metadata. | Verified |
| REQ-PER-003 | 18 | 9 | Allocate compute to available hardware and provide a CPU fallback where suitable. | Measured model/worker runs verify hardware allocation and supported CPU fallback. | Partial |
| REQ-VAL-005 | 15, 23; PROJECT_SCOPE.md | 4 | Preserve source authority and applicability when assessing similarities across jurisdictions. | Cross-source cases preserve distinct obligations and do not infer regulatory equivalence from similarity. | Pending |
| REQ-LNG-001 | PROJECT_SCOPE.md, owner direction 2026-12-19 | 3 | Use English for the system, edition selection, benchmarks, prompts, interfaces and generated content. Preserve evidence unchanged. | Reject unsupported or missing edition tags before intake and reuse. Verify English queries, examples and interface. | Verified |
