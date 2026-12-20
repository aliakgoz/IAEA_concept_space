# Implementation plan

**Scope update, 2026-12-19.** Use only English editions, input examples, tasks, interface text and outputs in every stage. Maintain the [English benchmark](documentation/SEMANTIC.md). Retain the [English transfer results](documentation/TRANSFER.md) alongside both v2 benchmarks.

All stages retain the complete ESKU architecture and the NROKS application scope in PROJECT_SCOPE.md. Use eligible IAEA publications first, then expand progressively to other nuclear and radiation sources. Task IDs and dependencies are in TASK_QUEUE.json. A stage is complete only when its requirements have implementation and verification evidence. See [BASELINE_AUDIT.md](documentation/BASELINE_AUDIT.md) for the initial mapping and environment review.

| Stage | Deliverable | Exit gate |
|---|---|---|
| 0 | Repository and baseline audit, environment inventory, requirements refinement | Every baseline section mapped; existing capabilities inventoried; compatibility and resource risks recorded |
| 1 | Canonical model, migrations, object store, outbox, auth, provenance, initial Temporal and budget controls | Persist and retrieve records; backup/restore; restart and permission tests pass |
| 2 | Universal import and source anchors, revision diff | Real documents import; source anchors verified; duplicate/revision regression tests pass |
| 3 | Embeddings, atom extraction, hybrid retrieval and NLI | Real queries return source-backed results; polarity and modality evaluation; budget controls tested |
| 4 | Concept discovery, typed relations and dynamic ontology | Create/match/merge/split/restore; evidence and downstream invalidation tested |
| 5 | 3D explorer, 2D views, semantic zoom, source viewer and concept paths | Interactive E2E tests, actual evidence links, navigation and performance tests |
| 6 | Full resource orchestration, provider routing, persistent workflows | Rate limits, budget exhaustion, retries, interruption/resumption, model migration tests |
| 7 | Consolidation, abstraction, exploration and cross-domain discovery | Multi-domain and ingestion-order evaluation; recursive work bounded; expert review available |
| 8 | Advanced validation, security, observability and operations | Access restrictions on derived data, review queues, audits and real metrics verified |
| 9 | Capacity evaluation and production readiness | Benchmarks, regression, backup/recovery and all applicable requirements verified or explicitly approved as open |

## Execution order for digital publications

The stage numbers identify acceptance gates. A subtask can start when its own inputs and its parent start dependencies are ready. Stage 3 can start after the foundation. It still requires Stage 2 for completion. This lets a search expose a missing paragraph or wrong source line while the parser is being built. All 95 prior requirements retain their owners and acceptance criteria. REQ-DOC-009 adds IAEA-only selection and ordering for the first two series.

| Order | Task | Dependency and benefit |
|---|---|---|
| 1 | 002-C, 003-A | Build a reversible reading order over native PDF evidence. Verify it with literal phrase retrieval before adding models. |
| 2 | 002-D, 002-E | [Batch priority and restart](documentation/PDF_BATCH.md) passed with self-authored files. TASK-002-E passed for SF-1 in the 16-edition personal test. Keep model use and publication separate. |
| 3 | 002-F, 003-B | [Revision impact](documentation/PDF_REVISIONS.md) and the [24-query retrieval baseline](evaluation/RETRIEVAL.md) passed on self-authored inputs. Keep the original query set and its misses for comparison. |
| 4 | 002-G | [PDF structure and format tests](documentation/STRUCTURE.md) passed on local examples. The two reading profiles preserve the original coordinates. DOCX, HTML and XML use element anchors. |
| 5 | 003-C | [Paired local retrieval and restart](documentation/SEMANTIC.md) measured on a separate authorized development sample. |
| 5a | 002-H | [Discovery, intake and preflight](documentation/ACQUISITION.md) passed for the supported routes. The additional records are bibliographic candidates only. |
| 5b | 003-E1 | [Offline replacement and recovery](documentation/WORKER_RECOVERY.md) passed with a CPU encoder. Keep independent source, database and checkpoint backups. |
| 5c | 002-K | The [official IAEA register](documentation/IAEA_HIERARCHY.md) orders 136 safety standards and 49 nuclear security publications. Retain other series separately. |
| 5c.1 | 002-L, 003-E2, 003-D | [Private file review](documentation/PERSONAL_REFERENCE.md) and restart passed for the first eligible IAEA publications. TASK-002-M [checked the first seven guides](documentation/GUIDE_REVIEW.md). The [independent store and simulated shutdown checks](documentation/PORTABLE_RECOVERY.md) passed locally. Evaluate entailment and scope separately from retrieval. |
| 5d | 003-E3 | When resources and processing locations are authorized, verify cross-host recovery, GPU quality, termination and actual costs. No automated rental. |
| 6 | 002-J, 002-I | Route missing text to review. Use OCR only where required. Obtain independent evaluation of the supported layouts and formats before accepting the document stage. |

Run `python -m scripts.check_plan` to see actionable tasks in priority order and external blockers. TASK-003-D1 [screened candidates and measured directed inference](documentation/ENTAILMENT.md). TASK-003-D2 compared the new policy on 48 pairs and 20 questions. Resume TASK-002-N at GSG-7 and NSS No. 10-G (Rev. 1). An independent expert must still check the two held figures. TASK-003-D3 now has [revocable review checkpoints](documentation/REVIEW_CHECKPOINT.md). Test synonym scope, evidence for answers and controlled model routing next. Keep the previous failures visible. Keep model experiments on separately authorized fixtures. Standard digital PDFs use native text without OCR.

TASK-003-D3 also supports [English topic ranking and private source navigation](documentation/CONCEPT_POINTERS.md). [Compare both search directions and check local context](documentation/CONCEPT_ALIGNMENT.md). Check independent questions and paragraph relevance separately before changing answer policy.

The [direct paragraph measurement](documentation/PARAGRAPH_MODEL.md) compares full paragraph bodies without topic prompts, then ranks established profiles separately. Prioritize independent judgment of missing topics, overlapping topics and changes in obligations. Keep source checks and search rules separate from neural ranking. Keep all earlier tests.

The [cross-document experiment](documentation/CROSS_DOCUMENT.md) isolates the new labels until grading. Next compare blind judgments on singletons, incomplete groups and similar statements with different obligations. Prioritize field observations. Keep the profile and group results separate.

## Working method

Implement vertical slices with permitted data and tests. Keep the application executable. Start basic validation, budget management, provenance, auth and test infrastructure in stage 1. Review each dependency's version, compatibility and license before pinning. Verify the full adopted stack at the production gate. Use local Docker Compose first for the integrated stack. Distribute workers and add Kubernetes when justified. Keep failed and blocked requirements in the queue.
