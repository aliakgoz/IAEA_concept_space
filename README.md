# NROKS — Nuclear and Radiation Open Knowledge Space

**English only.** The project uses English for its sources, concept labels, definitions, queries, examples, interfaces and generated output. Read the [language policy](PROJECT_SCOPE.md#language-policy) before importing material.

**Connecting nuclear and radiation knowledge through artificial intelligence.**

NROKS is a proposed AI-based research infrastructure for nuclear and radiation knowledge. It identifies concepts and relationships across publications, including statements that use different terminology. It continuously develops its knowledge structure and provides interactive 3D concept exploration with direct access to original source passages.

NROKS uses **ESKU (Evolving Semantic Knowledge Universe)** as its underlying, domain-independent knowledge-processing architecture. ESKU supports dynamic ontologies, semantic search, source traceability, knowledge consolidation and budget-controlled AI workflows.

The planned initial corpus will use eligible public IAEA publications. Later sources include OECD-NEA, EU and Euratom, NRC, ICRP, UNSCEAR, WENRA, ENSREG, national regulators and research institutions. See [PROJECT_SCOPE.md](PROJECT_SCOPE.md) for scope, source priorities and rights controls.

NROKS is an independent research initiative. It is not an official product or interpretation of any source organization.

**Current status** — The local Stage 1 foundation checks are complete. Stage 2 has a citation catalogue and an [authorized PDF importer](documentation/PDF_IMPORT.md) tested with self-authored documents and a separate personal reading collection. Stage 1 stores exact originals and knowledge records, runs durable source verification in Temporal and records authorized budget reservations in PostgreSQL. The [batch importer](documentation/PDF_BATCH.md) ranks approved files and resumes after an interruption. The [structured readers](documentation/STRUCTURE.md) link table cells to their PDF evidence and preserve original locations in DOCX, HTML and XML. The [hybrid retrieval experiment](documentation/SEMANTIC.md) compares 24 queries on a separate authorized sample and verifies restart after a lost acknowledgment. The [offline recovery test](documentation/WORKER_RECOVERY.md) restores a separate database and two buckets before continuing in a fresh CPU environment. The [paragraph search](documentation/PDF_READING.md) retrieves exact evidence from authorized digital PDFs. The [revision check](documentation/PDF_REVISIONS.md) tracks changed scope and evidence. Superseded passages require an explicit historical search. The [continuous checks](documentation/FOUNDATION_CHECKS.md#continuous-integration) exercise six services, including recovery after interruption. An [internal review command](documentation/KNOWLEDGE_RECORDS.md#review-a-relationship-change) compares exact relationship versions and their evidence.

The [cross-document experiment](documentation/CROSS_DOCUMENT.md) tests how the model finds a related paragraph in another document and when to withhold an unsuitable profile suggestion. It uses three new original English documents.

**Paragraph retrieval on 2026-12-20** — The [direct paragraph measurement](documentation/PARAGRAPH_MODEL.md) uses full English paragraphs to find related passages without search terms. A separate test ranks topic profiles. Read the examples of correct links, missed concepts and unrelated suggestions before using the scores.

**Semantic review on 2026-12-19** — The [English comparison](documentation/TRANSFER.md) recorded 38 correct decisions on 48 new pairs, up from 30 with the previous checks. On the original 40 it fell from 35 to 34. Reranking found all ten target paragraphs. Two unanswered questions also scored highly. All results remain experimental.

**Recovery on 2026-12-19** — A [private local handoff](documentation/PORTABLE_RECOVERY.md) verified 23 source files and a separate 18-paragraph CPU test across independent database and object services on one host. Remote GPU and billing checks are still open.

**IAEA coverage on 2026-12-19** — The [two-series register](documentation/IAEA_HIERARCHY.md) covers 136 safety standards and 49 nuclear security publications. The [page checks](documentation/GUIDE_REVIEW.md) cover 25 of 28 checked English PDFs. Three are view-only. The last verified private archive contains 23 files. GSG-5 and NSS No. 8-G (Rev. 1) await private intake. No publication entered a model. This repository contains no publication files or page indexes. The [demonstration site](https://nroks.aliakgoz.chatgpt.site/) is unchanged.

## Start with these files

| File | Purpose |
|---|---|
| PROJECT_SCOPE.md | NROKS identity, scope, source priorities and rights controls |
| AGENTS.md | Mandatory coding-agent session instructions |
| MASTER_PROMPT.md | Complete implementation instructions |
| ARCHITECTURE.md | 25-section reference design and appendices |
| REQUIREMENTS.md | Requirement register with permanent IDs and acceptance criteria |
| TRACEABILITY_MATRIX.md | Links from requirements to implementation and test evidence |
| documentation/BASELINE_AUDIT.md | Baseline coverage, host inventory and compatibility findings |
| documentation/PERSONAL_REFERENCE.md | File fingerprints, local-only searches and recovery checks |
| documentation/IAEA_HIERARCHY.md | Active IAEA series, source evidence, order, exclusions and search |
| documentation/IAEA_CATALOGUE.md | Pilot publication links, metadata search, reuse limits and import procedure |
| documentation/STRUCTURE.md | Search PDF cells with their headings and import DOCX, HTML and XML |
| documentation/PDF_REVISIONS.md | Compare an approved pair, record supersession and inspect affected evidence |
| evaluation/RETRIEVAL.md | Reproduce 24 development queries and inspect false matches and omissions |
| documentation/PDF_BATCH.md | Check the active ISBN subset or the 18 pilot editions under the designated login and retry a local batch safely |
| documentation/PDF_READING.md | Check paragraph order, inspect original lines and run an authorized literal search |
| documentation/PDF_IMPORT.md | Install the native reader, approve a file and find the exact evidence |
| documentation/SOURCE_ARCHIVE.md | Original storage, source access and cross-store restore |
| documentation/KNOWLEDGE_RECORDS.md | Canonical propositions, evidence and atom versions |
| documentation/DURABLE_JOBS.md | Temporal recovery and external budget reservations |
| documentation/WORKER_RECOVERY.md | Recover local embedding progress and test limits before a GPU pilot |
| documentation/FOUNDATION_CHECKS.md | Service accounts, untrusted text, index rebuild and the full local test command |
| IMPLEMENTATION_PLAN.md | Staged implementation and exit gates |
| TASK_QUEUE.json | Machine-readable persistent implementation backlog |
| PROJECT_STATE.md | Verified current state |
| DECISIONS.md | Architecture decision records |
| TOKEN_BUDGET.md | Runtime and development budget policy |
| KNOWN_ISSUES.md | Risks and blockers |
| SESSION_HANDOVER.md | Exact continuation instructions |
| CONTINUE_PROMPT.md | Copyable prompt for subsequent coding sessions |
| CHANGELOG.md | Change history |
| evaluation/EVALUATION_PLAN.md | Verification and benchmark strategy |

## Start development

Read [AGENTS.md](AGENTS.md) and [SESSION_HANDOVER.md](SESSION_HANDOVER.md) for the current task. Run `python -m scripts.check_plan` for ready tasks and external blockers. The development budget for paid external calls is zero.

## Verify the source records

Use Python 3.12 and the locked dependencies. Run these commands from the repository root.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements.lock
python -m pytest -q
```

The default test run skips integrations when their services are absent. For PDF tests, [install the separate PDF environment](documentation/PDF_IMPORT.md#install-the-reader) and set `ESKU_PDF_PYTHON`. For the full check, install the local test binaries and set `ESKU_NEO4J_DIST` as described in [Foundation checks](documentation/FOUNDATION_CHECKS.md). Run `python scripts/check_foundation.py` to create disposable services, scan for secrets and reject skipped tests.

To run the PostgreSQL integration tests, use a disposable local server with an administrative role that can create test databases and temporary roles. Include matching PostgreSQL `pg_dump` and `psql` clients in `PATH` for restore tests. Use SCRAM authentication for the temporary logins. Supply the administrator password in private configuration. The tests create uniquely named databases and remove them after each case.

```sh
ESKU_TEST_POSTGRES_DSN='host=127.0.0.1 dbname=postgres port=5432 sslmode=disable require_auth=scram-sha-256' python -m pytest -q
```

For a manual PostgreSQL smoke test, configure connection settings for an empty UTF-8 development database. Apply migrations in order.

```sh
psql -X -v ON_ERROR_STOP=1 -f infrastructure/postgresql/migrations/0001_source_records.sql
psql -X -v ON_ERROR_STOP=1 -f infrastructure/postgresql/migrations/0002_original_access.sql
psql -X -v ON_ERROR_STOP=1 -f infrastructure/postgresql/migrations/0003_knowledge_records.sql
psql -X -v ON_ERROR_STOP=1 -f infrastructure/postgresql/migrations/0004_canonical_entities.sql
psql -X -v ON_ERROR_STOP=1 -f infrastructure/postgresql/migrations/0005_jobs_and_budget.sql
psql -X -v ON_ERROR_STOP=1 -f infrastructure/postgresql/migrations/0006_service_access.sql
psql -X -v ON_ERROR_STOP=1 -f infrastructure/postgresql/migrations/0007_index_replay.sql
psql -X -v ON_ERROR_STOP=1 -f infrastructure/postgresql/migrations/0008_relationship_history.sql
psql -X -v ON_ERROR_STOP=1 -f infrastructure/postgresql/migrations/0009_projection_access.sql
psql -X -v ON_ERROR_STOP=1 -f infrastructure/postgresql/migrations/0010_rule_extraction.sql
psql -X -v ON_ERROR_STOP=1 -f infrastructure/postgresql/migrations/0011_bibliography.sql
psql -X -v ON_ERROR_STOP=1 -f infrastructure/postgresql/migrations/0012_pdf_import.sql
psql -X -v ON_ERROR_STOP=1 -f infrastructure/postgresql/migrations/0013_pdf_reading.sql
psql -X -v ON_ERROR_STOP=1 -f infrastructure/postgresql/migrations/0014_pdf_readiness.sql
psql -X -v ON_ERROR_STOP=1 -f infrastructure/postgresql/migrations/0015_pdf_revisions.sql
psql -X -v ON_ERROR_STOP=1 -f infrastructure/postgresql/migrations/0016_pdf_structure.sql
psql -X -v ON_ERROR_STOP=1 -f infrastructure/postgresql/migrations/0017_markup.sql
```

```python
import psycopg

from core.knowledge_model.source import OriginalContent, PlainTextSource, SourceDocument, SourceRevision
from infrastructure.postgresql.source_repository import SourceRepository

original = b"An example source."
document = SourceDocument(key="example.test:example-source")
revision = SourceRevision(
    document_id=document.id,
    edition_key="first",
    original=OriginalContent.from_bytes(original),
    title="Example source",
    media_type="text/plain",
)
source = PlainTextSource(revision, original)
fragment = source.capture(0, len("An example source."))
with psycopg.connect(autocommit=True) as connection:
    repository = SourceRepository(connection)
    repository.register_text_source(document, source, (fragment,))
    stored = repository.get_fragment(fragment.id)
    assert stored is not None
    print(source.resolve(stored))
```

Offsets count Unicode code points from zero. The end offset is exclusive. Use self-authored or otherwise permitted UTF-8 plain text for this smoke test. Use `SourceArchive` to register the exact original and check read grants. The archive guide gives the full integration test setup. [Original source storage and access](documentation/SOURCE_ARCHIVE.md)

## Repository and development status

This public repository is hosted at https://github.com/aliakgoz/IAEA_concept_space. The repository slug is retained for continuity.

Clone it to begin development:

```sh
git clone https://github.com/aliakgoz/IAEA_concept_space.git
cd IAEA_concept_space
```

No license is selected. Review ownership and licensing before distributing software or importing and redistributing publications. No external spending is authorized by example budgets.
