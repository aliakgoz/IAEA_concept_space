# Requirements traceability matrix

This matrix records implementation, acceptance evidence and open limits. The [baseline audit](documentation/BASELINE_AUDIT.md) covers design clauses. The [queue](TASK_QUEUE.json) records dependencies. Migration 0001 is `infrastructure/postgresql/migrations/0001_source_records.sql`.

| Requirement | Baseline § | Task | Code | Test ID / result | Evidence | Status / limitations |
|---|---|---|---|---|---|---|
| REQ-ARCH-001 | 1–3, 23–25 | TASK-000 | documentation/BASELINE_AUDIT.md | test_source_documents_are_covered_by_the_baseline_audit | Full baseline mapping and scope review | Verified. audit acceptance |
| REQ-ARCH-002 | 17–19 | TASK-009 | requirements.in, requirements.lock, documentation/FOUNDATION_CHECKS.md, scripts/ci_services.sh | Hash-locked local install and hosted runner setup in run 49996150336 | Verified the Python lock, service archives and MinIO module digest. Recorded server versions and license sources | Partial. Deployment and remaining stack review pending |
| REQ-ARCH-003 | 19, 21 | TASK-001 | core/, infrastructure/, scripts/check_foundation.py | test_core_has_no_provider_ui_or_storage_imports, local runner | Core imports are confined to the standard library, core and validation. All six test services ran locally | Verified. Module and local adapter boundaries |
| REQ-KNW-001 | 5, 7.1 | TASK-001 | core/knowledge_model, PostgreSQL migrations 0001 through 0004 | test_migration_keeps_original_source_ids_and_outbox_rows, test_atoms_round_trip_many_to_many_statements_and_concepts, test_restored_graph_keeps_exact_relationship_and_premise_versions | Stable source, proposition, atom, concept, relationship, inference, execution and map records. Evidence, conditions, validation and knowledge events retain their canonical identities or version locations | Verified. Canonical entity storage acceptance |
| REQ-KNW-002 | 5.2–5.3 | TASK-001 | infrastructure/postgresql/migrations/0003_knowledge_records.sql, infrastructure/postgresql/knowledge_repository.py | test_atoms_round_trip_many_to_many_statements_and_concepts | Exact fragments, multi-source evidence and bidirectional many-to-many atom and concept storage | Verified. Source links round-trip across two documents and multiple atoms |
| REQ-KNW-003 | 5.3 | TASK-001 | core/knowledge_model/knowledge.py, infrastructure/postgresql/knowledge_repository.py | test_proposition_round_trip_preserves_scope_modality_and_quantity, test_atoms_round_trip_many_to_many_statements_and_concepts | Persists modality, negation, context, conditions, exceptions and exact decimal quantities | Partial. Initial extraction regression cases in TASK-001-G. Semantic quality evaluation in TASK-003 |
| REQ-KNW-004 | 5.1, 7.3 | TASK-004 | — | Not run | — | Pending; not implemented |
| REQ-DB-001 | 10 | TASK-001 | core/source_traceability/archive.py, infrastructure/object_storage/s3.py, migrations 0001 and 0002 | test_s3_concurrent_put_preserves_one_original_version, test_archive_restores_exact_bytes_revision_anchor_and_grant | Canonical PostgreSQL records and SHA-256-addressed originals round-trip with conditional writes | Verified. Initial source storage acceptance |
| REQ-DB-002 | 10 | TASK-001 | infrastructure/index_replay.py, migration 0007 | test_replay_recovers_failed_writes_and_rebuilds_from_backup | Restored PostgreSQL data reproduced graph nodes, directed edges and sparse concept links in a fresh generation despite a failed Redis write | Verified. Structural indexes only. Semantic retrieval is in TASK-003 |
| REQ-DB-003 | 10 | TASK-001 | migrations 0001, 0003, 0007 and 0008, infrastructure/index_replay.py | test_late_commit_is_not_skipped, test_replay_recovers_failed_writes_and_rebuilds_from_backup, test_relationship_reversal_replays_original_and_changed_direction | Delivery survives a vector outage, a lost receipt and a late commit. Stable version IDs prevent duplicate links and points. Incremental and fresh generations match across edits and reversal | Verified. Replay for revision, concept, atom and relationship events |
| REQ-DB-004 | 10, 18 | TASK-001 | PostgreSQL migrations 0001 through 0008, infrastructure/object_storage/s3.py | test_projection_upgrade_backfills_old_versions, test_database_restore_keeps_authenticated_reader_and_revocation, test_atom_revisions_are_idempotent_and_restorable, test_archive_restores_exact_bytes_revision_anchor_and_grant, test_migration_keeps_sparse_legacy_versions_and_unknown_metadata, test_restore_preserves_history_evidence_and_exact_inference | Migration, native database restore, exact object recovery, authorization and reversible atom and relationship history passed | Verified. Local migration and recovery acceptance. Production recovery drills remain in TASK-009 |
| REQ-SEC-001 | App A | TASK-001 | infrastructure/postgresql/services.py, migration 0006, scripts/check_foundation.py | test_login_requires_scram_and_correct_service, test_database_restore_keeps_authenticated_reader_and_revocation, Gitleaks 8.30.1 | Incorrect credentials and role mismatches fail. Revoked access prevents object reads. No scanner findings in working files or branch history | Verified. Internal service authentication and source authorization |
| REQ-SEC-002 | App A | TASK-001 | core/source_traceability/text_input.py | test_untrusted_text_has_no_authority, test_text_stream_limits_and_invalid_input_fail_before_storage | The importer bounds input, rejects invalid text and stores embedded instructions only as data | Partial. Parser and model instruction boundaries remain in TASK-001-G. Test each format and model path as added |
| REQ-SEC-003 | App A | TASK-008 | infrastructure/postgresql/services.py, migrations 0006 and 0007 | test_job_ownership_and_dependencies, test_indexer_has_only_projection_access | Reader requests are principal-specific. The internal index view excludes source text, grants and prompts | Partial. Per-user derived querying and model routing pending |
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
| REQ-REL-002 | 6.2 | TASK-004 | core/knowledge_model/relations.py, infrastructure/postgresql/knowledge_repository.py | test_restored_graph_keeps_exact_relationship_and_premise_versions, test_incomplete_relationship_evidence_cannot_commit, test_authenticated_changes_reject_forged_actor_and_restore | Relationship revisions retain evidence, counterevidence, direction, confidence, validation and model execution. Source statement links resolve to exact fragments | Verified. Relationship version and evidence storage acceptance |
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
| REQ-VAL-001 | 15 | TASK-001 | core/knowledge_model/knowledge.py, migrations 0003 and 0008, infrastructure/review_relationship.py | test_atom_keeps_origin_separate_from_validation_and_counterevidence, test_atom_revisions_are_idempotent_and_restorable, test_internal_review_shows_changes_and_exact_atom_provenance | The authenticated JSON display resolves exact atom versions and separates origin, validation, confidence, scope, applicability and regulatory status | Verified. Schema and internal display tested. Browser explorer in TASK-005 |
| REQ-VAL-002 | 15 | TASK-004 | — | Not run | — | Pending; not implemented |
| REQ-VAL-003 | 15 | TASK-007 | core/knowledge_model/relations.py, PostgreSQL migration 0004 | test_restored_graph_keeps_exact_relationship_and_premise_versions, test_invalid_graph_references_rollback_entire_record, test_restore_preserves_history_evidence_and_exact_inference | Dependency lookups use exact premise and relationship versions. Broken foreign references roll back. Reversal preserves the cited relationship version | Partial. Automatic invalidation and re-evaluation remain in TASK-007 |
| REQ-VAL-004 | 15 | TASK-008 | — | Not run | — | Pending; not implemented |
| REQ-OPS-001 | 16 | TASK-008 | — | Not run | — | Pending; not implemented |
| REQ-OPS-002 | 16 | TASK-008 | infrastructure/postgresql/services.py, migration 0006 | test_budget_admin_is_bound_to_identity_and_cannot_change_usage | The authorization records the issuing principal. Counter edits and worker authorization fail | Partial. Administration UI, priority and scheduling operations pending |
| REQ-OPS-003 | 16 | TASK-008 | core/knowledge_model/execution.py, infrastructure/postgresql/budget_ledger.py | test_unknown_execution_keeps_capacity_held_until_recorded_reconciliation | Recorded token and decimal cost reconcile the matching external reservation | Partial. Runtime capture across provider adapters pending |
| REQ-PER-001 | 18–20 | TASK-009 | — | Not run | — | Pending; not implemented |
| REQ-PER-002 | 9.3, 12.3, 18 | TASK-009 | — | Not run | — | Pending; not implemented |
| REQ-TST-001 | 20, 21 | TASK-001 | .github/workflows/foundation.yml, scripts/ci_services.sh, scripts/run_ci.sh, scripts/check_foundation.py, tests/ | [GitHub Actions run 49996150336](https://github.com/aliakgoz/IAEA_concept_space/actions/runs/49996150336) passed 84 tests. The internal review addition passed in the 85-test local suite | The six-service workflow scans history and files, tests end-to-end recovery with isolated credentials and fails on skipped tests | Verified. Applicable Stage 1 tests in CI. Browser tests follow the explorer in TASK-005 |
| REQ-TST-002 | 20 | TASK-009 | — | Not run | — | Pending; not implemented |
| REQ-TST-003 | 20 | TASK-009 | — | Not run | — | Pending; not implemented |
| REQ-ARCH-004 | 21, App B | TASK-000 | documentation/BASELINE_AUDIT.md; SESSION_HANDOVER.md | test_requirements_matrix_and_stage_queue_agree | Requirements, traceability and task dependencies checked | Verified. current checkpoint audit |
| REQ-ARCH-005 | App B | TASK-000 | documentation/BASELINE_AUDIT.md; DECISIONS.md | Clean baseline inventory and Git diff review | Baseline design and project scope retained; changes isolated on a branch | Verified. current checkpoint review |
| REQ-ARCH-006 | 21, 25 | TASK-009 | — | Not run | — | Pending; not implemented |
| REQ-ARCH-007 | PROJECT_SCOPE.md; 1, 23 | TASK-002 | PROJECT_SCOPE.md, core/source_traceability/archive.py | test_collection_rights_are_checked_before_any_write, test_postgresql_round_trip_and_historical_anchor | Collection checks are domain independent. Source issuer and applicability survive persistence | Partial. Configurable source priority and actual eligible corpus pending |
| REQ-ARCH-008 | 17–21; MASTER_PROMPT.md §25 | TASK-000 | documentation/BASELINE_AUDIT.md | Host and repository inventory | Baseline SHA, host constraints and compatibility risks recorded | Verified |
| REQ-DB-005 | 10 | TASK-001 | migrations 0003, 0004, 0007 and 0008, infrastructure/postgresql/knowledge_repository.py | test_atom_revisions_are_idempotent_and_restorable, test_restore_preserves_history_evidence_and_exact_inference, test_competing_relationship_edits_and_identical_retries, test_relationship_edit_rolls_back_on_missing_evidence_or_event_failure, test_relationship_reversal_replays_original_and_changed_direction | Edits retain request, actor, reason, predecessor, evidence, model and validation. Restoring a version appends a record and preserves inference links and replay order | Verified. Metadata missing from earlier imports remains unknown |
| REQ-DOC-008 | 4.3 | TASK-002 | — | Not run | — | Pending |
| REQ-SEM-005 | 6.3; MASTER_PROMPT.md §7 | TASK-003 | — | Not run | — | Pending |
| REQ-ONT-006 | 17 | TASK-004 | — | Not run | — | Pending |
| REQ-SRH-005 | 13 | TASK-005 | — | Not run | — | Pending |
| REQ-SEC-005 | App A; MASTER_PROMPT.md §18 | TASK-003 | core/source_traceability/text_input.py, tests/test_service_access.py | test_untrusted_text_has_no_authority | Untrusted plain text containing a tool request cannot start a job or authorize access or spend | Partial. Test the future model and tool boundary in TASK-003 |
| REQ-SEC-006 | App A | TASK-001 | infrastructure/postgresql/services.py, migrations 0002, 0006 and 0007 | test_service_role_cannot_acquire_admin_or_edit_history, test_minio_reader_role_cannot_write_list_or_delete | All six PostgreSQL logins passed privilege checks. The MinIO reader has read-only object scope | Partial. TASK-001-G must restrict the derived service accounts and verify denied operations |
| REQ-WFL-007 | 9.5; MASTER_PROMPT.md §12 | TASK-001 | core/jobs.py, core/verification_policy.py, infrastructure/postgresql/job_repository.py | test_temporal_restarts_same_workflow_and_checks_source_access, test_job_ownership_and_dependencies | Restart recovered job input, principal, dependencies, priority, runtime estimate, external allowance, criteria, retry settings, run ID and receipt | Verified. Persisted verification plan and result. General scheduling remains in TASK-006 |
| REQ-PER-003 | 18 | TASK-009 | — | Not run | — | Pending |
| REQ-VAL-005 | 15, 23; PROJECT_SCOPE.md | TASK-004 | — | Not run | — | Pending |
