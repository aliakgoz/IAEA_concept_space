# Implementation plan

All stages retain the complete ESKU architecture and the NROKS application scope in PROJECT_SCOPE.md. Use eligible IAEA publications first, then expand progressively to other nuclear and radiation sources. Source expansion is not a replacement for the functional development stages. Task IDs and dependencies are in TASK_QUEUE.json. A stage is complete only when its requirements have implementation and verification evidence. The supplied requirements are an initial register; audit completeness before implementation.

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

## Working method

Implement vertical slices with real data and tests. Keep the application executable. Basic validation, budget management, provenance, auth and test infrastructure start in stage 1, not at the end. Pin dependencies only after compatibility checks. Use local Docker Compose first; distribute workers and add Kubernetes only if justified. A failed or blocked requirement stays in the queue. Do not claim that the initial documentation package implements the system.
