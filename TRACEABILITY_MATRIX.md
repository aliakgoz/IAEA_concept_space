# Requirements traceability matrix

This matrix records implementation, acceptance evidence and open limits. The [baseline audit](documentation/BASELINE_AUDIT.md) covers design clauses. The [queue](TASK_QUEUE.json) records dependencies. Migration 0001 is `infrastructure/postgresql/migrations/0001_source_records.sql`.

| Requirement | Baseline § | Task | Code | Test ID / result | Evidence | Status / limitations |
|---|---|---|---|---|---|---|
| REQ-ARCH-001 | 1–3, 23–25 | TASK-000 | documentation/BASELINE_AUDIT.md | test_source_documents_are_covered_by_the_baseline_audit | Full baseline mapping and scope review | Verified. audit acceptance |
| REQ-ARCH-002 | 17–19 | TASK-009 | requirements.in, requirements.lock, documentation/DURABLE_JOBS.md | Clean lock install and 57 local tests | Temporal Python SDK 1.38.0 and CLI 1.10.2 verified with PostgreSQL and MinIO | Partial. Later stack and production distribution review pending |
| REQ-ARCH-003 | 19, 21 | TASK-001 | core/source_traceability/archive.py, PostgreSQL and S3 adapters | tests/test_source_archive_integration.py | Provider-independent source archive verified with separate real adapters | Partial. Integrated local deployment pending |
| REQ-KNW-001 | 5, 7.1 | TASK-001 | core/knowledge_model, PostgreSQL migrations 0001 through 0004 | test_migration_keeps_original_source_ids_and_outbox_rows, test_atoms_round_trip_many_to_many_statements_and_concepts, test_restored_graph_keeps_exact_relationship_and_premise_versions | Stable source, proposition, atom, concept, relationship, inference, execution and map records. Evidence, conditions, validation and knowledge events retain their canonical identities or version locations | Verified. Canonical entity storage acceptance |
| REQ-KNW-002 | 5.2–5.3 | TASK-001 | infrastructure/postgresql/migrations/0003_knowledge_records.sql, infrastructure/postgresql/knowledge_repository.py | test_atoms_round_trip_many_to_many_statements_and_concepts | Exact fragments, multi-source evidence and bidirectional many-to-many atom and concept storage | Verified. Source links round-trip across two documents and multiple atoms |
| REQ-KNW-003 | 5.3 | TASK-001 | core/knowledge_model/knowledge.py, infrastructure/postgresql/knowledge_repository.py | test_proposition_round_trip_preserves_scope_modality_and_quantity, test_atoms_round_trip_many_to_many_statements_and_concepts | Persists modality, negation, context, conditions, exceptions and exact decimal quantities | Partial. Extraction regression cases remain in TASK-003 |
| REQ-KNW-004 | 5.1, 7.3 | TASK-004 | — | Not run | — | Pending; not implemented |
| REQ-DB-001 | 10 | TASK-001 | core/source_traceability/archive.py, infrastructure/object_storage/s3.py, migrations 0001 and 0002 | test_s3_concurrent_put_preserves_one_original_version, test_archive_restores_exact_bytes_revision_anchor_and_grant | Canonical PostgreSQL records and SHA-256-addressed originals round-trip with conditional writes | Verified. Initial source storage acceptance |
| REQ-DB-002 | 10 | TASK-001 | — | Not run | — | Pending; not implemented |
| REQ-DB-003 | 10 | TASK-001 | PostgreSQL migrations 0001 and 0003, infrastructure/postgresql/knowledge_repository.py | test_atom_write_rolls_back_for_missing_evidence_or_outbox_failure, test_atom_revisions_are_idempotent_and_restorable | Revision and atom history use transactional outbox writes, and identical atom edits replay safely | Partial. Event delivery and derived-store replay pending |
| REQ-DB-004 | 10, 18 | TASK-001 | PostgreSQL migrations 0001 through 0005, infrastructure/object_storage/s3.py | test_migration_keeps_previous_model_execution_records, test_unknown_execution_keeps_capacity_held_until_recorded_reconciliation, test_restored_graph_keeps_exact_relationship_and_premise_versions | Migration preserves previous executions. PostgreSQL restore retains budget holds, history and source records | Partial. Broader operational recovery remains pending |
| REQ-SEC-001 | App A | TASK-001 | core/source_traceability/archive.py, PostgreSQL migration 0002 | test_denied_read_does_not_contact_object_storage, test_least_privilege_reader_checks_grants_and_rights | Authorization denies unresolved grants and unknown collection rights | Partial. Service authentication and complete secret scanning pending |
| REQ-SEC-002 | App A | TASK-001 | — | Not run | — | Pending; not implemented |
| REQ-SEC-003 | App A | TASK-008 | core/source_traceability/archive.py, PostgreSQL migration 0002 | test_least_privilege_reader_checks_grants_and_rights, test_archive_restores_exact_bytes_revision_anchor_and_grant | Revision grants remain separate for two revisions with the same original digest | Partial. Permissions for derived records, search and model requests pending |
| REQ-SEC-004 | App A | TASK-008 | — | Not run | — | Pending; not implemented |
| REQ-DOC-001 | 4.1 | TASK-002 | — | Not run | — | Pending; not implemented |
| REQ-DOC-002 | 4.1 | TASK-002 | — | Not run | — | Pending; not implemented |
| REQ-DOC-003 | 4.2 | TASK-002 | core/knowledge_model/source.py, core/source_traceability/archive.py, PostgreSQL migration 0001 | test_stable_identity_keeps_content_and_edition_distinct, test_collection_rights_are_checked_before_any_write | Stable revision metadata, SHA-256 duplicate identification and collection permission gate | Partial. Source monitoring and end-to-end ingestion coverage pending |
| REQ-DOC-004 | 4.3 | TASK-002 | — | Not run | — | Pending; not implemented |
| REQ-DOC-005 | 4.3 | TASK-002 | core/knowledge_model/source.py | test_fragment_round_trip_keeps_exact_unicode_range; test_rejects_changed_bytes_and_forged_anchor | Code-point offsets and exact revision text survive record serialization | Partial. page, paragraph, layout, section anchors and other formats pending |
| REQ-DOC-006 | 4.4 | TASK-002 | — | Not run | — | Pending; not implemented |
| REQ-DOC-007 | 4.4 | TASK-002 | migration 0001; infrastructure/postgresql/source_repository.py | test_postgresql_round_trip_and_historical_anchor | Two different byte versions with a shared issuance key are readable | Partial. supersession and historical applicability queries pending |
| REQ-SEM-001 | 6.1 | TASK-003 | — | Not run | — | Pending; not implemented |
| REQ-SEM-002 | 6.1–6.2 | TASK-003 | — | Not run | — | Pending; not implemented |
| REQ-SEM-003 | 6.3 | TASK-003 | — | Not run | — | Pending; not implemented |
| REQ-SEM-004 | 6.1, 17 | TASK-006 | — | Not run | — | Pending; not implemented |
| REQ-REL-001 | 6.2 | TASK-004 | core/knowledge_model/relations.py, PostgreSQL migration 0004 | test_each_baseline_relationship_type_round_trips_with_direction_and_scope | All 19 baseline types persist with ordered endpoints and scoped conditions | Verified. Directed type storage acceptance |
| REQ-REL-002 | 6.2 | TASK-004 | core/knowledge_model/relations.py, infrastructure/postgresql/knowledge_repository.py | test_restored_graph_keeps_exact_relationship_and_premise_versions | Relationship revisions retain evidence, counterevidence, direction, confidence, validation and model execution. Source statement links resolve to exact fragments | Verified. Relationship version and evidence storage acceptance |
| REQ-REL-003 | 6.2–6.3 | TASK-004 | — | Not run | — | Pending; not implemented |
| REQ-CON-001 | 7.2 | TASK-004 | — | Not run | — | Pending; not implemented |
| REQ-CON-002 | 7.2 | TASK-004 | — | Not run | — | Pending; not implemented |
| REQ-ONT-001 | 7.3 | TASK-004 | — | Not run | — | Pending; not implemented |
| REQ-ONT-002 | 7.3 | TASK-004 | — | Not run | — | Pending; not implemented |
| REQ-ONT-003 | 7.4 | TASK-007 | — | Not run | — | Pending; not implemented |
| REQ-ONT-004 | 7.4, 8 | TASK-007 | — | Not run | — | Pending; not implemented |
| REQ-ONT-005 | 7.4, 23 | TASK-007 | — | Not run | — | Pending; not implemented |
| REQ-AI-001 | 9.2, 17 | TASK-003 | — | Not run | — | Pending; not implemented |
| REQ-AI-002 | 9.2, 17 | TASK-006 | — | Not run | — | Pending; not implemented |
| REQ-AI-003 | 9.1 | TASK-003 | — | Not run | — | Pending; not implemented |
| REQ-TKN-001 | 9.4 | TASK-001 | core/budget.py, infrastructure/postgresql/budget_ledger.py, migration 0005 | test_external_spend_requires_an_authorized_nonzero_allowance | External reservation requires an explicit budget with sufficient currency and token capacity | Verified. Default denial and zero allowance acceptance |
| REQ-TKN-002 | 9.4 | TASK-006 | infrastructure/postgresql/budget_ledger.py, migration 0005 | test_competing_reservations_cannot_exceed_the_same_budget | Independent provider and model budgets control monetary and token use | Partial. Time windows, request categories and rate controls remain in TASK-006 |
| REQ-TKN-003 | 9.4 | TASK-006 | infrastructure/postgresql/budget_ledger.py, PostgreSQL migration 0005 | test_competing_reservations_cannot_exceed_the_same_budget, test_unknown_execution_keeps_capacity_held_until_recorded_reconciliation | Atomic reservations, single dispatch and exact reconciliation retain unknown outcomes and account for overages | Verified. Reservation and reconciliation acceptance |
| REQ-TKN-004 | 9.4 | TASK-006 | — | Not run | — | Pending; not implemented |
| REQ-TKN-005 | 9.1, 9.4 | TASK-006 | — | Not run | — | Pending; not implemented |
| REQ-TKN-006 | 9.4 | TASK-006 | — | Not run | — | Pending; not implemented |
| REQ-WFL-001 | 8, 9.5 | TASK-001 | workflows/source_verification.py, infrastructure/temporal/source_verification.py, PostgreSQL migration 0005 | test_temporal_restarts_same_workflow_and_checks_source_access | A running workflow resumes with the same Temporal run and PostgreSQL job after restart and duplicate submission | Verified. Temporal restart and job identity acceptance |
| REQ-WFL-002 | 8, 9.5 | TASK-006 | — | Not run | — | Pending; not implemented |
| REQ-WFL-003 | 9.5 | TASK-006 | workflows/source_verification.py, infrastructure/postgresql/job_repository.py | test_temporal_restarts_same_workflow_and_checks_source_access | Durable retry and verification receipt survive worker and server restart | Partial. Pause, cancellation and dead-letter handling remain in TASK-006 |
| REQ-WFL-004 | 9.5 | TASK-006 | — | Not run | — | Pending; not implemented |
| REQ-WFL-005 | 8, 22 | TASK-007 | — | Not run | — | Pending; not implemented |
| REQ-WFL-006 | 8 | TASK-007 | — | Not run | — | Pending; not implemented |
| REQ-SPA-001 | 11.1 | TASK-005 | core/knowledge_model/spatial.py, PostgreSQL migration 0004 | test_map_versions_are_atomic_and_immutable | Visual coordinates belong to a specific map and carry a separate semantic space reference | Partial. Search independence tests remain in TASK-005 |
| REQ-SPA-002 | 11.2 | TASK-005 | core/knowledge_model/spatial.py, infrastructure/postgresql/knowledge_repository.py | test_map_versions_are_atomic_and_immutable, test_restored_graph_keeps_exact_relationship_and_premise_versions | Complete map versions and position records persist atomically and restore by version | Partial. Projection, alignment and drift tests remain in TASK-005 |
| REQ-SPA-003 | 11.2 | TASK-005 | — | Not run | — | Pending; not implemented |
| REQ-UI-001 | 12.1 | TASK-005 | — | Not run | — | Pending; not implemented |
| REQ-UI-002 | 12.1 | TASK-005 | — | Not run | — | Pending; not implemented |
| REQ-UI-003 | 12.1, 12.5 | TASK-005 | — | Not run | — | Pending; not implemented |
| REQ-UI-004 | 12.2 | TASK-005 | — | Not run | — | Pending; not implemented |
| REQ-UI-005 | 12.3 | TASK-005 | — | Not run | — | Pending; not implemented |
| REQ-UI-006 | 12.4 | TASK-005 | — | Not run | — | Pending; not implemented |
| REQ-UI-007 | 12.5 | TASK-005 | — | Not run | — | Pending; not implemented |
| REQ-SRH-001 | 13 | TASK-003 | — | Not run | — | Pending; not implemented |
| REQ-SRH-002 | 12.5, 13 | TASK-005 | — | Not run | — | Pending; not implemented |
| REQ-SRH-003 | 13 | TASK-007 | — | Not run | — | Pending; not implemented |
| REQ-SRH-004 | 13 | TASK-007 | — | Not run | — | Pending; not implemented |
| REQ-SRC-001 | 14 | TASK-005 | — | Not run | — | Pending; not implemented |
| REQ-SRC-002 | 14 | TASK-005 | — | Not run | — | Pending; not implemented |
| REQ-SRC-003 | 14 | TASK-005 | — | Not run | — | Pending; not implemented |
| REQ-VAL-001 | 15 | TASK-001 | core/knowledge_model/knowledge.py, PostgreSQL migration 0003 | test_atom_keeps_origin_separate_from_validation_and_counterevidence, test_atom_revisions_are_idempotent_and_restorable | Atom origin, validation status, confidence, applicability and regulatory status persist independently | Partial. Display and authenticated review workflow pending |
| REQ-VAL-002 | 15 | TASK-004 | — | Not run | — | Pending; not implemented |
| REQ-VAL-003 | 15 | TASK-007 | core/knowledge_model/relations.py, PostgreSQL migration 0004 | test_restored_graph_keeps_exact_relationship_and_premise_versions, test_invalid_graph_references_rollback_entire_record | Dependency lookups use exact premise and relationship versions. Broken foreign references roll back | Partial. Automatic invalidation and re-evaluation remain in TASK-007 |
| REQ-VAL-004 | 15 | TASK-008 | — | Not run | — | Pending; not implemented |
| REQ-OPS-001 | 16 | TASK-008 | — | Not run | — | Pending; not implemented |
| REQ-OPS-002 | 16 | TASK-008 | — | Not run | — | Pending; not implemented |
| REQ-OPS-003 | 16 | TASK-008 | core/knowledge_model/execution.py, infrastructure/postgresql/budget_ledger.py | test_unknown_execution_keeps_capacity_held_until_recorded_reconciliation | Recorded token and decimal cost reconcile the matching external reservation | Partial. Runtime capture across provider adapters pending |
| REQ-PER-001 | 18–20 | TASK-009 | — | Not run | — | Pending; not implemented |
| REQ-PER-002 | 9.3, 12.3, 18 | TASK-009 | — | Not run | — | Pending; not implemented |
| REQ-TST-001 | 20, 21 | TASK-001 | requirements.lock, tests/ | 57 local tests passed | Unit, PostgreSQL, MinIO, Temporal restart, concurrency and recovery tests passed | Partial. CI and browser end-to-end suites pending |
| REQ-TST-002 | 20 | TASK-009 | — | Not run | — | Pending; not implemented |
| REQ-TST-003 | 20 | TASK-009 | — | Not run | — | Pending; not implemented |
| REQ-ARCH-004 | 21, App B | TASK-000 | documentation/BASELINE_AUDIT.md; SESSION_HANDOVER.md | test_requirements_matrix_and_stage_queue_agree | Requirements, traceability and task dependencies checked | Verified. current checkpoint audit |
| REQ-ARCH-005 | App B | TASK-000 | documentation/BASELINE_AUDIT.md; DECISIONS.md | Clean baseline inventory and Git diff review | Baseline design and project scope retained; changes isolated on a branch | Verified. current checkpoint review |
| REQ-ARCH-006 | 21, 25 | TASK-009 | — | Not run | — | Pending; not implemented |
| REQ-ARCH-007 | PROJECT_SCOPE.md; 1, 23 | TASK-002 | PROJECT_SCOPE.md, core/source_traceability/archive.py | test_collection_rights_are_checked_before_any_write, test_postgresql_round_trip_and_historical_anchor | Collection checks are domain independent. Source issuer and applicability survive persistence | Partial. Configurable source priority and actual eligible corpus pending |
| REQ-ARCH-008 | 17–21; MASTER_PROMPT.md §25 | TASK-000 | documentation/BASELINE_AUDIT.md | Host and repository inventory | Baseline SHA, host constraints and compatibility risks recorded | Verified |
| REQ-DB-005 | 10 | TASK-001 | PostgreSQL migration 0003, infrastructure/postgresql/knowledge_repository.py | test_atom_revisions_are_idempotent_and_restorable | Changes retain prior and next version, reason, actor, model, validation and versioned evidence | Partial. Other knowledge entities still need change history |
| REQ-DOC-008 | 4.3 | TASK-002 | — | Not run | — | Pending |
| REQ-SEM-005 | 6.3; MASTER_PROMPT.md §7 | TASK-003 | — | Not run | — | Pending |
| REQ-ONT-006 | 17 | TASK-004 | — | Not run | — | Pending |
| REQ-SRH-005 | 13 | TASK-005 | — | Not run | — | Pending |
| REQ-SEC-005 | App A; MASTER_PROMPT.md §18 | TASK-003 | — | Not run | — | Pending |
| REQ-SEC-006 | App A | TASK-001 | PostgreSQL migration 0002, documentation/SOURCE_ARCHIVE.md | test_least_privilege_reader_checks_grants_and_rights, test_minio_reader_role_cannot_write_list_or_delete | Restricted PostgreSQL lookup and MinIO GetObject-only role verified | Partial. Other service roles remain under TASK-001-E |
| REQ-WFL-007 | 9.5; MASTER_PROMPT.md §12 | TASK-001 | core/jobs.py, infrastructure/postgresql/job_repository.py, migration 0005 | test_temporal_restarts_same_workflow_and_checks_source_access | Job request, queue, principal, run ID, state and receipt persist. Temporal stores the retry policy | Partial. General dependency, priority and resource metadata remain at the Stage 1 gate |
| REQ-PER-003 | 18 | TASK-009 | — | Not run | — | Pending |
| REQ-VAL-005 | 15, 23; PROJECT_SCOPE.md | TASK-004 | — | Not run | — | Pending |
