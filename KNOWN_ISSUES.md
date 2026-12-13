# Known issues and open risks

| ID | Issue | Status / planned action |
|---|---|---|
| KI-001 | Integrated application runtime pending | The PostgreSQL source slice works. Service authentication, workflows, broader knowledge processing and deployment follow the staged plan. |
| KI-002 | Exact ontology evolution accuracy unknown | Open; expert-labelled benchmark, merge/split checks |
| KI-003 | False equivalence, modality loss, context loss | Open; NLI, evidence checks and regression cases |
| KI-004 | Inference error propagation | Open; dependency invalidation and reversible changes |
| KI-005 | Token use, cost, hardware and throughput unknown | Open; configure budgets and measure |
| KI-006 | Projection distortion and layout instability | Open; stability metrics and graph evidence |
| KI-007 | Cross-store consistency and model migrations | The initial PostgreSQL revision event is atomic. Delivery, replay, rebuild and model migration continue in the queue. |
| KI-008 | Software compatibility, licensing and document rights | Source dependencies and PostgreSQL 17.12 passed a local compatibility check. Review remaining components before adoption and rights before collecting or publishing source documents. |
| KI-009 | Access leakage via derived graph/vector data | Open; enforce permissions and test |
| KI-010 | Full ASD-STE100 dictionary compliance not checked | Open; separate terminology review if required |
| KI-011 | Baseline coverage and independent review | TASK-000 completed the first clause mapping. Automated checks verify section and requirement references. Independent technical review remains open. |
| KI-012 | No remote GitHub repository provisioned | Resolved; public repository and main branch exist at aliakgoz/IAEA_concept_space. |
| KI-013 | Source rights and regulatory differences between organizations | Open; verify collection, processing and redistribution rights; record issuer, jurisdiction, revision and applicability before use. |
| KI-014 | Original object storage and restricted source access | TASK-001-B owns exact-byte object storage, authorization and tested restore of an original linked to a PostgreSQL revision. Current tests use self-authored UTF-8 examples. |

Record new risks, owners, mitigation and verification evidence here. Do not close issues without evidence.
