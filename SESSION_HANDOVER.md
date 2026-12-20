# Session handover

Continue in English only. Retain English v2 and the separate transfer measurements. Keep the original PDF, prior commits and private recovery data intact. No alternate-language workflow is planned. Resume TASK-002-N.

## Withheld suggestions and new groups · 2026-12-20

Read the [cross-document experiment](documentation/CROSS_DOCUMENT.md) and preserve the frozen labels, calibration run and score matrices. In TASK-003-D3 obtain independent judgments of field observations and singletons. Test roles, obligations and exceptions separately from topic similarity. Do not tune on the transfer cases. Continue TASK-002-N in published series order.

## Paragraph retrieval · 2026-12-20

See the [direct paragraph measurement](documentation/PARAGRAPH_MODEL.md). Keep the original inputs and all three score matrices frozen. Continue TASK-003-D3 with a separate blind reference set that tests closely related subjects, absent topics, duty holders and exceptions. Use independent judgments. Check that the model can withhold unrelated profiles before any acceptance policy changes. Continue TASK-002-N for the publication queue. No external inference or spending was enabled.

## Checkpoint 2026-12-18

TASK-000 completed on the audit of architecture 1.1. TASK-001-A added source records, the initial PostgreSQL migration and an atomic revision outbox event. The source-record code and Python dependency lock are in the implementation branch. [Baseline audit](documentation/BASELINE_AUDIT.md) · [Traceability matrix](TRACEABILITY_MATRIX.md)

TASK-001-B adds exact original storage and a PostgreSQL grant for each principal and revision. The registration path validates collection permission, preserves original bytes and commits metadata after the object write. Migration 0002 adds read grants and keeps existing records. [Source archive](documentation/SOURCE_ARCHIVE.md)

TASK-001-C1 adds migration 0003 for sections, statements, propositions, concepts and source-backed atoms. The atom repository stores evidence and concept links with each version. It checks expected versions, accepts identical request retries and writes an outbox event with each committed version. Restoration creates a new version with the earlier evidence, model reference and validation state. [Canonical knowledge records](documentation/KNOWLEDGE_RECORDS.md)

TASK-001-C2 adds migration 0004 for relationship versions, inference dependencies, model executions and visual map snapshots. References pin exact atom or relationship versions and keep source evidence traceable. The migration retains legacy atom history and allows an atom to identify the matching model execution. [Canonical knowledge records](documentation/KNOWLEDGE_RECORDS.md)

TASK-001-D adds migration 0005 for verification jobs and external budget reservations. The workflow verifies access and exact original bytes and retains its receipt. The ledger requires an explicit budget and commits each dispatch claim once. Model observations use the reservation ID to reconcile the hold. [Durable jobs and external budgets](documentation/DURABLE_JOBS.md)

TASK-001-E adds migration 0006 for authenticated service profiles and migration 0007 for index replay. PostgreSQL remains the authority for delivery receipts and sparse concept coordinates. The local runner exercises all six services with temporary credentials. [Foundation checks](documentation/FOUNDATION_CHECKS.md)

TASK-001-F adds migration 0008, attributed edits, exact restoration, an [internal review command](documentation/KNOWLEDGE_RECORDS.md#review-a-relationship-change) and the [Foundation workflow](.github/workflows/foundation.yml). The [IAEA coverage table](PROJECT_STATE.md#iaea-coverage) records 11 references in the site demonstration and zero documents in the research corpus. No production or site deployment was part of this task.

TASK-001-G adds migrations 0009 and 0010. The local service tests cover restricted replay and privileged setup, authenticated graph writes, explicit receipt assignments and recovery. Controlled English extraction stores proposed atoms under their own rule origin. The selection interface makes no model calls.

TASK-002-A adds migration 0011 and an independent [IAEA catalogue](documentation/IAEA_CATALOGUE.md). The pilot registered 18 English editions locally. The catalogue stores bibliographic information only. The public demonstration has no connection to this database. No website, main branch or production changes were made.

TASK-002-B adds migration 0012 and a [native PDF reader](documentation/PDF_IMPORT.md) in a second Python environment. The operator binds each imported file to its source login, ISBN citation, edition and original fingerprint. Retrieval checks the grant, active permission and original object. The stored PDF evidence uses physical pages and Unicode offsets in a frozen native text layer. It supports a printed paragraph prefix on one line. No IAEA text, new public site content, main-branch change or production deployment is part of this work.

TASK-002-C and TASK-003-A add migration 0013, a separate [reading order and literal search](documentation/PDF_READING.md) and queue schema 2. No OCR runs on usable native text. A page without readable body text goes to inspection. The digital PDF development check remains separate from expert acceptance. Stage 3 can start with controlled evidence and still requires Stage 2 for completion.

TASK-002-D adds migration 0014, [issuer priorities, private readiness and restartable batch imports](documentation/PDF_BATCH.md). The committed layout identifies a completed file under the active permission lock. Replay uses the original list of citation and revision IDs. Keep the manifest and service configuration private.

TASK-002-F adds migration 0015 and [selective PDF revision comparison](documentation/PDF_REVISIONS.md). Reader grants are separate for each revision. The operator records a reviewed replacement with an immutable report. Affected versions remain available for review. TASK-003-B freezes the [literal retrieval evaluation](evaluation/RETRIEVAL.md), including the original false positives and four paraphrase misses.

TASK-002-G adds [structured evidence](documentation/STRUCTURE.md). Migration 0016 preserves the original reading profile and adds a second one. Migration 0017 protects authorized imports for DOCX, HTML and XML. Publisher layouts still need independent evaluation. The HTML test report is a separate local deliverable. No changes were made to the public website.

## Recovery checkpoint on 2026-12-19

[Portable recovery](documentation/PORTABLE_RECOVERY.md) passed in two new services on one host. All 23 original byte streams matched. The prior private database was missing in a fresh environment. Reconstruction from the verified 26 IAEA files was a separate step before the restore drill. Never assume private state is present because source code or a static report exists. Keep the archive, trusted seal, authority history and access credentials separate. Verify freshness and roles before resuming. The CPU exercise used a self-authored fixture. No IAEA source entered a model.

## Semantic checkpoint on 2026-12-19

TASK-003-D1 added [context screening, two-way inference and repeatable CPU records](documentation/ENTAILMENT.md). Use the recorded evidence in Git. A fresh execution environment can lack local weights, previous work and private checkpoints. Verify all input fingerprints. The two clean runs agreed on all directional scores. Do not re-enable telemetry or network access in the model process.

## Transfer and guide checkpoint on 2026-12-19

TASK-003-D2 measured 48 new pairs and 20 new questions. See [the decision table, missed cases and restart commands](documentation/TRANSFER.md). TASK-002-N screened 132 more pages. The [file slots and held diagrams](documentation/GUIDE_REVIEW.md) are separate from the last verified private backup. A restored working directory can lag behind the draft branch. Compare the full tree and check local changes before editing.

## Next actions

1. Read baseline and control files. Inspect Git and the latest push check on draft PR 1. Reproduce the full run with both locked environments and six [disposable services](documentation/FOUNDATION_CHECKS.md). Run `python -m scripts.check_plan` for ready work.
2. Continue TASK-002-N. Confirm the private backup identity, restore to separate storage and check all 23 prior imports. Reconcile current permissions. Import slots 27 and 28 privately if eligible. Verify a fresh replay and sample locations. Check the two SSR diagrams independently before release. Continue the separate IAEA tracks at GSG-6 and NSS No. 9-G (Rev. 1).
3. Keep TASK-003-E3 blocked. Before rental require independent host resources, scoped access, encrypted transfer, device checks and a verified provider shutdown path. The Runpod network volume lacks S3 bucket versioning.
4. Begin TASK-003-D3 with revocable review records for the ten new misses, the regression in pairs 2–4 and the four unresolved questions across the two sets. Test scoped verb equivalence and direct answer evidence on fresh English material. Keep publication inference and external dispatch off. Retain TASK-002-I and J for independent evaluation and missing text.

## Personal reference checkpoint

Read [the guide review](documentation/GUIDE_REVIEW.md) and [initial private run](documentation/PERSONAL_REFERENCE.md). Current scope is 26 file identities and 23 imports. The page screen covers all 128 flagged pages and holds two damaged definition diagrams. Keep private originals, derived text, grants and indexes outside Git. The personal run created no semantic candidates or model requests.

## IAEA hierarchy checkpoint

TASK-002-K used the IAEA committee register, its complete English safety collection and the IAEA electronic index. The 185 records have 220 subject references. The catalogue upgrade preserved the prior 18 citations and earlier observations. The first registration added 185 series rows and seven new citations, the second added zero. All 24 verified ISBNs in the register were withheld from file processing. The focused hierarchy, batch and historical compatibility run passed 15 tests. The independent demonstration site is unchanged.

## Local controller checkpoint

TASK-003-E1. The [recovery guide](documentation/WORKER_RECOVERY.md) documents migration 0019, the new CONTROLLER role, the encoder profile and the opt-in experiment. Two CPU measurements in separate interpreter environments matched the same output fingerprints. An interrupted controller with two writes and one receipt recovered 16 paragraphs and computed the last two. A final audit reused all 18. A clean worker interpreter had no PostgreSQL, MinIO, Neo4j, Qdrant, Redis or Temporal client. No second host was used. The [result](evaluation/worker_recovery_v1.json) covers only the local CPU experiment.

The prior 203-test local suite ran before the change. A focused run passed 37 tests for worker isolation, storage recovery, limits, access, intake and retrieval. The database upgrade on an isolated copy retained all 18 citations and 1,506 DOI entries with zero original revisions and model permissions. Use the draft branch push check for final full-suite results.

## Acquisition checkpoint

Migration 0018 stores public observations outside the permission system. Two complete reads had identical digests. With a catalogue login, registration added 1,506 rows, then zero. The 18 source citations remained separate with no active PDF permits or claims. The combined search includes 1,518 records, with 44 review flags at row level. A local test measured 18 synthetic paragraphs twice at 248 tokens. No hosted worker ran. [Methods, limitations and commands](documentation/ACQUISITION.md)

## Local retrieval checkpoint

[Methods and replay](documentation/SEMANTIC.md). A second CPU run reproduced the same cases and scores. A process stopped after saving eight embeddings. The next process computed ten and the combined eighteen matched fresh results. Test cloud service behavior independently. No deployment or paid inference.

## Retained verification

- Installed `requirements.lock` with hash verification into a clean Python 3.12.16 environment. Ran `python -m pytest -q` with `ESKU_TEST_POSTGRES_DSN` set to an isolated PostgreSQL 17.12 server and its native clients in `PATH`. Result 17 passed. This includes a PostgreSQL dump and restore of two revisions, an exact historical anchor and their outbox events.
- Applied migration 0001 to a disposable database, registered a test source, restarted PostgreSQL and read the same document, revision, exact fragment and single outbox event. Stopped the test server after verification.
- Checked Git whitespace and preserved all 84 baseline requirement IDs. Added 11 requirements. Verified section coverage, requirement ownership and the dependency graph in `tests/test_project_records.py`.
- At TASK-001-B, installed the updated hash-locked dependencies in a clean Python 3.12.16 environment. Ran `python -m pytest -q` with PostgreSQL 17.12, MinIO on loopback, native PostgreSQL utilities and the MinIO administration client. Result 31 passed with no skips. Test startup used the MinIO loopback-address fallback described in the source archive guide. Stopped both test servers after verification.
- Confirmed an upgrade from migration 0001, one object version under concurrent writes, recovery from an unsuccessful database commit, and byte-for-byte restoration into a new bucket linked to the restored revision and grant. Verified PostgreSQL role restrictions and a real MinIO reader without write, list or delete permissions.
- At TASK-001-C1, ran the full suite with the existing hash-locked Python environment, PostgreSQL 17.12, the loopback MinIO build and both administration clients. Result 41 passed with no skips. Exercised migration of pre-existing source rows, exact links to more than one source revision, competing edits, failed event writes and native PostgreSQL backup and restore of atom versions. Stopped both test servers after verification.
- At TASK-001-C2, ran the full suite with the same local infrastructure. Result 51 passed with no skips. Tests persisted all 19 baseline relationship types, pinned inference dependencies to exact versions, validated execution provenance, rejected broken references and restored the new records from a PostgreSQL backup. Model and spatial values were test fixtures. Stopped the test servers after verification.
- At TASK-001-D, installed the updated hash-locked Python dependencies and verified the Temporal CLI 1.10.2 archive SHA-256. Ran the full local suite with PostgreSQL 17.12, loopback MinIO, Temporal Server 1.32.3 and Python SDK 1.38.0. Result 57 passed with no skips. The restart test interrupted a running activity with a temporary storage failure, restarted the Temporal server and worker, and recovered the same run. Budget tests verified zero allowance, racing requests, a single committed claim and restoration of a pending hold followed by reconciliation. The local services were stopped after verification.

- At TASK-001-E, installed all 39 locked packages with hash verification in a clean Python 3.12.16 environment. The dependency check passed. The disposable local runner scanned the working tree and current branch history with Gitleaks 8.30.1. It reported no findings. The suite passed 77 tests with no skips and stopped the services.
- Six fresh PostgreSQL SCRAM logins passed positive and negative access checks. An authenticated reader retained its revision grant in a restored database. Revocation prevented another object read. A text fixture that contained instructions and a fake tool request created no grant, job, execution or budget.
- The Temporal restart recovered the original job with a completed dependency, nondefault priority and runtime estimate. Replay survived an interrupted vector write, a lost database acknowledgment and a late commit. A fresh generation from a PostgreSQL backup reproduced the expected graph and concept coordinates while the Redis write failed. Missing collections and missing graph generations require a fresh rebuild.

- At TASK-001-F, the isolated local push check and [GitHub Actions run 49996150336](https://github.com/aliakgoz/IAEA_concept_space/actions/runs/49996150336) each passed 84 tests with no skips. The hosted worker used unmodified MinIO. Both secret scans reported no findings. Service setup and teardown completed. The restricted local host required the loopback build described in the source archive guide.
- Verified sparse historical numbering, concurrent changes, retry conflicts, invalid actors, failed commits, restoration from PostgreSQL backup and retention of the original inference version. A fresh projection matched incremental replay for three directed versions and two unchanged membership vectors.
- With the internal review command, the full local suite passed 85 tests with no skips. The new test compares version 2 to version 1 after a restoration creates version 3. It checks provenance, validation, confidence, applicability, scope and regulatory status independently, and rejects a reader login.

- At TASK-001-G and TASK-002-A the local six-service suite passed 110 tests, with zero skips and no Gitleaks findings. All disposable services stopped. The previous hosted run passed 85 tests at e64d4f0. Check the latest Foundation job on the draft branch for current hosted evidence.
- Replay tests verified PostgreSQL receipt isolation, explicit reassignment of a legacy login, revocation without data loss, Redis write-only keys, collection restrictions in Qdrant, TLS graph credentials, failed writes and complete recovery. The writer can read projection events but cannot read source text or update receipts.
- Four controlled-language cases retained modality, polarity, scope, context, condition, exception, evidence and exact quantity precision after PostgreSQL retrieval. Invalid statements, role injection, unauthorized AI use and conflicting catalogue fields were rejected.
- A separate local PostgreSQL 17.12 run registered 18 citations, then zero on retry. Title search returned three safety case references. The isolated test also restored all 18 ISBN identities from a backup. All 18 source links returned HTTP 200 with a PDF media type. No full texts entered the corpus. The persistent local test cluster was shut down after verification.

- At TASK-002-B the full local check passed 124 tests with no skips. Both locked Python environments passed dependency checks. Gitleaks reported no findings. The disposable services stopped. Local MinIO used the loopback test build. This checkpoint includes 14 PDF tests.
- The two-page fixture linked a stored rule-derived proposal to page 2, line 2 and printed paragraph 2.3. Its bounding box enclosed the known baseline. A separate 90-degree page test checked the transformed box and displayed dimensions. Empty pages retained their physical positions.
- Concurrent retries used one parser call, one object version and one registration event. A failed database commit left no partial source rows. Retry reused the object. Database restore retained the original statement and permission. Withdrawal denied subsequent imports and reader lookups. A separate edition and a corrected file retained access to earlier evidence under its own grant.

- At TASK-002-C and TASK-003-A, 141 local tests passed with no skips. Both Python environments passed dependency checks. Gitleaks found no issues in the history or working tree. All disposable services stopped. The local MinIO build uses the loopback test adjustment.
- The PDF tests included a five-page development document, a drawing-order permutation, 36 exact locations, 23 logical blocks, one page without native text, cross-page phrase retrieval, withdrawal and backup recovery. Eleven uncertain blocks were excluded from ordinary search.
- An isolated copy of the previous PostgreSQL pilot upgraded through migrations 0012 and 0013. All 18 citation IDs matched the reviewed batch. There were zero active PDF permissions, original revisions, parsed layouts, reading orders or claims. The copy was stopped after verification.

- At TASK-002-D the local six-service suite passed 148 tests without skips. Both environments passed their dependency checks. Gitleaks reported no issues and all disposable services stopped. A private copy of the pilot upgraded to 0014 and returned 18 editions with no active grant. No IAEA full texts entered the database.
- The self-authored batch recovered from a database error on the middle file and an interruption before an additional revision. Two simultaneous restarts read the remaining file only once. A withdrawal after preflight prevented a new file open. See [test outcomes](documentation/PDF_BATCH.md#verification-on-2026-12-17).

- At TASK-002-F and TASK-003-B the local six-service suite passed 159 tests with no skips. Both environments passed dependency checks. Gitleaks reported no issues and the disposable services stopped. The isolated catalogue copy upgraded to migration 0015. All 18 citations matched, with zero permissions, source revisions, knowledge atoms or outbox events.
- A four-edition example reproduced changes in layout, modality and application scope. Backup and restore preserved the exact historical lines. The literal reference set contains 24 requests. Before the boundary check three extra results were returned. After the change 13 of 17 expected passages were recovered with no extra matches. No project AI calls or OCR ran.

- At TASK-002-G all 189 local tests passed without skips. The offline catalogue copy upgraded through migration 0017 with all 18 citations and no permits, source revisions, claims or outbox events. Repeated continuation captions at the top margin first lost four data rows. After adjusting only the clearance above repeated headers, the three-page table test retained all six rows and rejected a continuation after intervening prose. All 34 source locations and both PDF drawing orders passed. The DOCX, HTML and XML tests retained all twelve expected test elements. A database restore preserved the separate withdrawal and active grants.
- No OCR, model or external budget ran. Both dependency checks passed, Gitleaks returned no findings and all disposable services stopped. See [limits and expected outputs](documentation/STRUCTURE.md).

The test setup is in [README.md](README.md). Corpus rights, production credentials, a distribution license and an approved external spend budget remain open. Use the public repository for code and permitted test data.
