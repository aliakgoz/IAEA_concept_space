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
| KI-013 | Source rights and regulatory differences between organizations | Open; verify collection, processing and redistribution rights; record issuer, jurisdiction, revision and applicability before use. |
| KI-014 | Original object storage and restricted source access | Initial source reads and cross-store restores verified in TASK-001-B. Local authentication and revocation passed in TASK-001-E. Production access controls for derived records remain in TASK-008. |
| KI-015 | Object-store maintenance and retention | The MinIO community release is an isolated compatibility target. Verify a maintained distribution and the applicable license before deployment. Design reference-aware retention for shared and unreferenced objects under REQ-SEC-004. |
| KI-016 | Canonical entity coverage and derived access | TASK-001-C2 verified storage of the remaining entity records. Authenticated services passed local checks. User-facing derived reads remain in TASK-008. |
| KI-017 | General job scheduling and operational recovery | Local source verification resumes the same run after restart. Service roles and dependency metadata passed restart checks. General priority scheduling and coordinated production recovery remain open. |
| KI-018 | Stage 1 verification coverage | TASK-001-F verified relationship history, internal review and continuous checks. TASK-001-G covers remaining extraction, untrusted input and service privilege evidence. |
| KI-019 | Input formats and instruction handling | Bounded UTF-8 text is data only. Test each future parser and model tool path before enabling it. Keep acquisition and external processing subject to separate rights checks. |
| KI-020 | Local service credentials | Use the test runner only on an isolated host. PostgreSQL service roles are scoped. The test Neo4j instance uses its initial account and Redis uses a test password. Qdrant uses a private test API key. Limit the indexer to its own data and required operations. Test denial of unrelated reads, writes and administrative actions in TASK-001-G. |

Record new risks, owners, mitigation and verification evidence here. Do not close issues without evidence.
