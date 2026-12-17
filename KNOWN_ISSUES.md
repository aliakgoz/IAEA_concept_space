# Known issues and open risks

| ID | Issue | Status / planned action |
|---|---|---|
| KI-001 | Integrated application runtime pending | Six services pass local and hosted tests with disposable credentials. The application API, Compose profile and deployment are pending. |
| KI-002 | Exact ontology evolution accuracy unknown | Open; expert-labelled benchmark, merge/split checks |
| KI-003 | False equivalence, modality loss, context loss | Structured atom fields now preserve modality, negation and context. Extraction quality, NLI and expert evaluation remain open. |
| KI-004 | Inference error propagation | Exact premise and relationship dependencies are recorded. Automatic invalidation and re-evaluation remain in TASK-007. |
| KI-005 | Token use, cost, hardware and throughput unknown | The ledger tests use synthetic model observations and verify reservations and reconciliation. Provider dispatch and actual workload measurements remain open. |
| KI-006 | Projection distortion and layout instability | Open; stability metrics and graph evidence |
| KI-007 | Cross-store consistency and model migrations | Local replay and recovery passed for structural projections. Add continuous checks for partial corruption, production cutover and embedding migration. |
| KI-008 | Software compatibility, licensing and document rights | Source dependencies and PostgreSQL 17.12 passed a local compatibility check. Review remaining components before adoption and rights before collecting or publishing source documents. |
| KI-009 | Access leakage via derived graph/vector data | The index service can access only the projection and receipts. The derived stores still contain restricted links. Keep them private pending per-user query enforcement. |
| KI-010 | Full ASD-STE100 dictionary compliance not checked | Open; separate terminology review if required |
| KI-011 | Baseline coverage and independent review | TASK-000 completed the first clause mapping. Automated checks verify section and requirement references. Independent technical review remains open. |
| KI-012 | No remote GitHub repository provisioned | Resolved; public repository and main branch exist at aliakgoz/IAEA_concept_space. |
| KI-013 | Source rights and regulatory differences between organizations | Eighteen IAEA citations have no full-text permission record. Verify the permitted uses of each source before acquisition. A working link or a bibliographic record grants no access to the original or a model. |
| KI-014 | Original object storage and restricted source access | Initial source reads and cross-store restores verified in TASK-001-B. Local authentication and revocation passed in TASK-001-E. Production access controls for derived records remain in TASK-008. |
| KI-015 | Object-store maintenance and retention | The MinIO community release is an isolated compatibility target. Verify a maintained distribution and the applicable license before deployment. Design reference-aware retention for shared and unreferenced objects under REQ-SEC-004. |
| KI-016 | Canonical entity coverage and derived access | TASK-001-C2 verified storage of the remaining entity records. Authenticated services passed local checks. User-facing derived reads remain in TASK-008. |
| KI-017 | General job scheduling and operational recovery | Local source verification resumes the same run after restart. Service roles and dependency metadata passed restart checks. General priority scheduling and coordinated production recovery remain open. |
| KI-018 | Stage 1 verification coverage | The 17 local Stage 1 checks have evidence. Verify additional formats, live model adapters and production access separately. See TASK-002, TASK-003 and TASK-008. |
| KI-019 | Input formats and instruction handling | The current plain-text, controlled-language, local selection and bibliographic interfaces have negative tests. Verify each new parser and model adapter before enabling it. |
| KI-020 | Local service credentials | The replay process has a restricted graph protocol, collection-specific token and write-only Redis prefix. The trusted graph writer retains the native Neo4j Community account. Isolate its OS account, secrets and dedicated instance. Review production role and transport controls before deployment. |
| KI-021 | Native PDF coverage and isolation | TASK-002-B verified synthetic native text on Linux x86-64. Inspect extracted text against the displayed original. Unsupported fonts, hidden text, ambiguous numeric prefixes, columns and multi-line paragraphs need review. TASK-002-C handles controlled one- and two-column text and reports uncertainty. Review the unresolved structures under TASK-002-G and TASK-002-I. Verify production isolation separately in TASK-008. |
| KI-022 | PDF revisions and withdrawals | TASK-002 detects changed lines. Historic applicability, automatic impact analysis and selective reprocessing remain open. New reads check permission, but existing copies and derived data require separate controls in TASK-008. |
| KI-023 | Literal search and native text limits | TASK-003-A searches one authorized revision and verifies the original on each read. Review blocks and missing body text can hide a relevant passage. Calibrate retrieval with TASK-003-B before comparing hybrid search. No automatic OCR or model dispatch. |
| KI-024 | Batch restart and acquisition | Replay requires the trusted input manifest. A committed layout is a database checkpoint. It cannot detect a missing archived object. Use a separate authorized read or verification job. TASK-002-H covers upload, directories and authorized monitoring. Reconcile unreferenced objects under KI-015. |

Record new risks, owners, mitigation and verification evidence here. Do not close issues without evidence.
