# Project state

**2026-12-20 · Cross-document retrieval** — The [cross-document experiment](documentation/CROSS_DOCUMENT.md) used three original PDFs. Seven of eight absent subjects formed exact groups. Five also had every profile withheld. Four groups mixed topics. The model did not name the groups or approve links. Independent reference judgments remain open.

**2026-12-20 · Paragraph retrieval** — The [direct paragraph measurement](documentation/PARAGRAPH_MODEL.md) checked 56 complete bodies in an original English PDF. Of the 48 that have a profile, 44 found an expected subject first by cosine and 43 after reranking. No profile participated in the paragraph comparison. TASK-003-D3 remains open.

**English-only checkpoint, 2026-12-19.** The active search and inference sets include English v2 and the separate English transfer tests. Prior evidence is preserved in Git. Admission and reuse require reviewed English metadata. No new IAEA documents or verified claims were added.

**Current state** — Stage 0 audit and local Stage 1 foundation checks complete. Stage 2 document processing in progress. Checkpoint 2026-12-20.

- TASK-000 mapped the reference architecture, both appendices, the master prompt and NROKS scope. The audit recorded added requirements, available hardware and integration risks. [Baseline audit](documentation/BASELINE_AUDIT.md)
- TASK-001-A implements stable document, revision and fragment IDs, payload fingerprints and exact UTF-8 text anchors. PostgreSQL stores these records with a transactional revision outbox event. A repeated write of the same record makes no extra event. A conflicting payload with the same ID is rejected.
- TASK-001-B stores exact originals in an S3-compatible bucket and checks a durable grant for the requested revision before reading. The original stays keyed by SHA-256. Migration 0002 preserves existing source records and adds the restricted access lookup.
- TASK-001-C1 adds source sections and statements, typed propositions, concepts and many-to-many atom evidence. Atom versions preserve model reference, origin and validation. Changes and reversals append snapshots and outbox events in one transaction. [Canonical knowledge records](documentation/KNOWLEDGE_RECORDS.md)
- TASK-001-C2 completes the canonical data model with directed relationship versions, inference dependencies, model executions and versioned visual maps. The PostgreSQL migration preserves the existing source and atom history. [Canonical knowledge records](documentation/KNOWLEDGE_RECORDS.md)
- TASK-001-D adds durable source verification and a PostgreSQL ledger for explicit external budgets. A Temporal workflow resumed the same run after a transient object-store failure and restart. The ledger serializes competing claims and retains unresolved reservations. [Durable jobs](documentation/DURABLE_JOBS.md)
- TASK-001-E implements six authenticated PostgreSQL service profiles, bounded plain-text input, verification job metadata and replay into private local indexes. [Foundation checks](documentation/FOUNDATION_CHECKS.md)
- At TASK-001-E the clean local run passed 77 tests with no skips. PostgreSQL 17.12, MinIO, Temporal Server 1.32.3, Neo4j 5.26.35, Qdrant 1.20.4 and Redis 8.12.2 ran locally. A new index generation from a PostgreSQL backup reproduced five nodes, six edges and two sparse membership vectors from the test fixture. [Session handover](SESSION_HANDOVER.md)
- TASK-001-F preserves relationship change history through edits, reversal, database recovery and index replay. The [internal review command](documentation/KNOWLEDGE_RECORDS.md#review-a-relationship-change) compares exact records. The [first hosted run](https://github.com/aliakgoz/IAEA_concept_space/actions/runs/49996150336) passed 84 tests. The suite with the review command passed 85 locally without skips.
- TASK-001-G completes local acceptance for the 17 Stage 1 [requirements](REQUIREMENTS.md). Controlled English test clauses retain their original meaning fields after persistence. The local selector is limited to the supplied evidence. The replay process uses restricted graph, vector and cache operations. The trusted Neo4j writer is isolated from replay. Production roles and live model tests remain open.
- TASK-002-A adds the first [searchable IAEA catalogue](documentation/IAEA_CATALOGUE.md). The combined suite passed 110 tests locally without skips.
- TASK-002-B adds [authorized PDF intake](documentation/PDF_IMPORT.md). All 124 tests passed locally, including 14 PDF tests with self-authored documents. The adapter links each approved revision to a citation, preserves the original and lets a reader trace a stored proposal to a physical page, line, printed paragraph label and bounding box. The tests also cover a separate edition and recovery from a PostgreSQL backup. No IAEA text was used.
- TASK-002-C and TASK-003-A add [digital PDF reading order and literal search](documentation/PDF_READING.md). All 141 tests passed locally. The original 36 line locations in the five-page development document stayed available. Search returned both physical lines of a paragraph on consecutive pages. A raster-only page went to review. No OCR or AI ran.
- TASK-002-D adds [private edition readiness and batch import](documentation/PDF_BATCH.md). All 148 tests passed locally without skips. A seven-entry batch separated missing, invalid, withheld and duplicate inputs. Only the failed file needed a retry after a database failure. Two concurrent restarts preserved one registration event per revision.
- TASK-002-F adds [revision history and selective comparison](documentation/PDF_REVISIONS.md). Four approved test editions produced zero new proposals for a layout change, one for a modal change and four for a change of applicability. Confirmed historical access after database restore.
- TASK-003-B adds a [24-query development baseline](evaluation/RETRIEVAL.md). Correct passages stayed at 13 of 17 after numeric checks removed three extra matches. Four paraphrases remain unresolved. The prior checkpoint passed 159 local tests.
- TASK-002-G adds [structured PDF evidence and DOCX, HTML and XML imports](documentation/STRUCTURE.md). Both PDF drawing orders matched 34 source positions. Each of the three other formats retained four test blocks, element paths and original bytes. All 189 local tests passed without skips. Independent review remains open.
- Stage 2 has eight verified requirements and two partial requirements. Stage 3 has an early search implementation and still needs Stage 2 before acceptance. Run `python -m scripts.check_plan` for the next steps. TASK-002-N has the highest ready priority. Follow with TASK-003-D3 for durable review. TASK-003-E3 needs authorized infrastructure. TASK-002-E and L passed for the personal reference scope. [Task queue](TASK_QUEUE.json) · [Draft pull request](https://github.com/aliakgoz/IAEA_concept_space/pull/1)

- TASK-003-C completed the [CPU development benchmark](documentation/SEMANTIC.md) with real local models and an interrupted process. Retrieval reached 16 of 16 positive top hits. A score-only cutoff still selected five of eight unsupported controls. No claim was accepted. No GPU or cloud service was used.

- TASK-002-H adds [publication discovery and monitored intake](documentation/ACQUISITION.md). Manual uploads, directory changes and a disposable TLS origin exercised exact grants and restart behavior. A separate CPU preflight measured 248 tokens in the 18 numbered development paragraphs. No publication entered that test.

- TASK-003-E1 verified [local controller recovery](documentation/WORKER_RECOVERY.md). A deliberate exit left two objects and one database receipt. The restored CPU process reused 16 paragraphs, computed two and then reused all 18 on a second read. All source locations and three vector representations matched the reference. The run did not require a GPU, remote host or provider spending.

## Semantic review on 2026-12-19

TASK-003-D2 completed the [new English comparison](documentation/TRANSFER.md). Agreement gave 38 correct decisions out of 48 compared with 30 under D1. It suggested 14 correct links and held ten more, including eight of ten one-way relations. The earlier 40 fell from 35 correct to 34. The 20 new questions produced ten correct first hits and two high scoring but unsupported first hits. All 100 candidate positions matched. No answer or graph edge was created.

TASK-003-D1 [replayed 24 English queries and evaluated 40 pairs](documentation/ENTAILMENT.md). The 0.5 screen retained all 13 supported first hits and flagged all five unsupported candidates above that cutoff. Without the cutoff two unsupported questions remain unresolved. All 120 original candidate positions matched. A separate local NLI run and replay recovered all 40 pairs. Context checks held 27, including a passive construction and four one-way relations. The 13 remaining suggestions matched the development labels. The next task extends this evaluation. No source was promoted to a knowledge claim.

## Offline recovery on 2026-12-19

TASK-003-E2 completed an [independent storage exercise](documentation/PORTABLE_RECOVERY.md) on a single host. The private reference data was first reconstructed because an older working environment did not contain the previous database. All 26 IAEA files matched the exact manifest. The new private snapshot and separate object store restored 23 originals and their reading order. A fresh replay reused all 23. Older history was not recovered.

A separate self-authored CPU experiment reused 16 paragraphs, computed two and verified all 18 on replay. All three vector comparisons matched. A missing write reply, interrupted transfer, stale grant or ledger and changed backup were tested. Provider operations were simulated. No external spending or live provider changes occurred.

## IAEA coverage

TASK-002-N checked GSG-5 and NSS No. 8-G (Rev. 1). The same 185 records now have 31 verified ISBNs. There are 28 checked files with 2,886 pages, 25 screened with 2,638 pages, 137 page holds and 18 held diagram regions. Two new files await private archive intake and restart checks. Three remain view-only.

TASK-002-M checked the [first guides and 128 page flags](documentation/GUIDE_REVIEW.md). At that checkpoint the two series had 185 publications and 29 ISBNs. Of 26 exact English files, 23 entered the private collection with 2,506 pages. Three remain view-only. A local copy of the stopped object store and a restored database reproduced 259 sampled literal results and all 23 file identities. This is a source test. No IAEA concept or paragraph association has been accepted.

### Initial private reference check

TASK-002-L and E passed in a [private local reference run](documentation/PERSONAL_REFERENCE.md). All eight SF and GSR editions entered first. The two series yielded 19 file identities and 16 private imports. These have 1,698 physical pages, 79,101 native lines and 65,032 reading blocks. The initial screening flagged 96 pages. Restoring the database and restarting private storage recovered all 180 sampled search results. No IAEA model jobs, atoms or public text exports were created.

### Earlier catalogue-only checks

TASK-002-K created the [current two-series register](documentation/IAEA_HIERARCHY.md) exclusively from IAEA sources. The November 6 status report supplies 136 safety standards and 49 nuclear security publications. Keep SF-1 and requirements ahead of guides. Start Nuclear Security with No. 20. The project uses the IAEA portal order within each level. The 44 historical review flags have no role in selection, ordering or completeness.

A copy upgraded to migration 0020 preserved all original records. Registration inserted 185 series entries and seven additional ISBN citations. Repeat registration added zero. The 25 ISBN citations include 24 in scope plus the earlier TECDOC-1814. None of the 24 has a file permit. No IAEA publication has entered text processing or model inference.

### Earlier checks

A separate catalogue copy upgraded from migration 0018 to 0019 without changes to the 18 citations or 1,506 DOI records. The file permissions, source and claim counts stayed at zero.

On 2026-12-18 two public Crossref reads produced the same [snapshot](data/iaea/crossref-2026-12-18/manifest.json). A local catalogue copy migrated through 0018. It stored 1,506 separate DOI records and inserted zero on repeat. Six editions matched the original pilot on normalized ISBN, title and year. The union has 1,518 entries and 44 flagged rows. These counts include component records and possible duplicates. They do not measure all IAEA publications. Languages are unknown for 1,500 records. There are still zero acquired IAEA full texts, zero associated model jobs and zero IAEA knowledge atoms.

The 2026-12-17 pilot registered **18 citations, zero full texts and zero extracted IAEA claims** in a local PostgreSQL database. Repeating the import inserted zero records. A title search for “safety case” returned GSG-3, SSG-23 and IAEA-TECDOC-1814. On 2026-12-18 an offline copy upgraded through migration 0017 retained all 18 edition IDs. The private report placed all 18 in the first priority tier. The copy contained no permits, source revisions, claims or registration events. All seven GSR parts are present. The catalogue contains no abstracts or publication text. It has no collection or model permissions.

The [introduction site](https://nroks.aliakgoz.chatgpt.site/) remains a separate static demonstration. Its second version has 15 curated concepts and 17 connections. It cites 11 of the 18 catalogued editions.

| Map topic | References in the demonstration | Concept count |
|---|---|---|
| Safety | SF-1, GSR Part 2, SSR-2/1 (Rev. 1), SSG-68 | 6 |
| Security | Nuclear Security Series Nos. 7, 13 and 20 | 3 |
| Radiation protection | GSR Part 3 | 2 |
| Waste management | SSG-40, SSR-5, GSR Part 6 | 4 |

The link for Nuclear Security Series No. 7 goes to a catalogue. The management examples refer to GSR Part 2 requirements 6, 7 and 12. The SSR-5 examples include requirements 12, 13 and 20. These are reference links only.

For the first real import in TASK-002, check collection, processing and redistribution rights separately. Record the exact edition, original digest and verified source anchors. Count imported documents separately from revisions, indexed passages and website references. Track automated extraction and retrieval in TASK-003.

Update this file after each significant change. Use verified facts and exact evidence only.
