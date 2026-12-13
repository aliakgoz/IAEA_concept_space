# Known issues and open risks

| ID | Issue | Status / planned action |
|---|---|---|
| KI-001 | Integrated application runtime pending | The PostgreSQL source slice works. Service authentication, workflows, broader knowledge processing and deployment follow the staged plan. |
| KI-002 | Exact ontology evolution accuracy unknown | Open; expert-labelled benchmark, merge/split checks |
| KI-003 | False equivalence, modality loss, context loss | Structured atom fields now preserve modality, negation and context. Extraction quality, NLI and expert evaluation remain open. |
| KI-004 | Inference error propagation | Exact premise and relationship dependencies are recorded. Automatic invalidation and re-evaluation remain in TASK-007. |
| KI-005 | Token use, cost, hardware and throughput unknown | The ledger tests use synthetic model observations and verify reservations and reconciliation. Provider dispatch and actual workload measurements remain open. |
| KI-006 | Projection distortion and layout instability | Open; stability metrics and graph evidence |
| KI-007 | Cross-store consistency and model migrations | PostgreSQL revision and atom changes use transactional outbox events. Delivery, derived-store replay and model migration continue in the queue. |
| KI-008 | Software compatibility, licensing and document rights | Source dependencies and PostgreSQL 17.12 passed a local compatibility check. Review remaining components before adoption and rights before collecting or publishing source documents. |
| KI-009 | Access leakage via derived graph/vector data | Open; enforce permissions and test |
| KI-010 | Full ASD-STE100 dictionary compliance not checked | Open; separate terminology review if required |
| KI-011 | Baseline coverage and independent review | TASK-000 completed the first clause mapping. Automated checks verify section and requirement references. Independent technical review remains open. |
| KI-012 | No remote GitHub repository provisioned | Resolved; public repository and main branch exist at aliakgoz/IAEA_concept_space. |
| KI-013 | Source rights and regulatory differences between organizations | Open; verify collection, processing and redistribution rights; record issuer, jurisdiction, revision and applicability before use. |
| KI-014 | Original object storage and restricted source access | Initial source reads and cross-store restores verified in TASK-001-B. Production authentication and access controls for derived records remain with TASK-001-E and TASK-008. |
| KI-015 | Object-store maintenance and retention | The MinIO community release is an isolated compatibility target. Verify a maintained distribution and the applicable license before deployment. Design reference-aware retention for shared and unreferenced objects under REQ-SEC-004. |
| KI-016 | Canonical entity coverage and derived access | TASK-001-C2 verified storage of the remaining entity records. Service authentication and derived reads remain in TASK-001-E and TASK-008. |
| KI-017 | General job scheduling and operational recovery | Local source verification resumes the same run after restart. General dependency and priority handling, service roles and coordinated production recovery remain in the task queue. |

Record new risks, owners, mitigation and verification evidence here. Do not close issues without evidence.
