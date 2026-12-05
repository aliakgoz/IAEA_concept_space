# NROKS — Nuclear and Radiation Open Knowledge Space

**Connecting nuclear and radiation knowledge through artificial intelligence.**

NROKS is a proposed AI-based research infrastructure for nuclear and radiation knowledge. It identifies concepts and relationships across publications, including statements that use different terminology. It continuously develops its knowledge structure and provides interactive 3D concept exploration with direct access to original source passages.

NROKS uses **ESKU (Evolving Semantic Knowledge Universe)** as its underlying, domain-independent knowledge-processing architecture. ESKU supports dynamic ontologies, semantic search, source traceability, knowledge consolidation and budget-controlled AI workflows.

The initial corpus consists of eligible public IAEA publications. Later sources include OECD-NEA, EU and Euratom, NRC, ICRP, UNSCEAR, WENRA, ENSREG, national regulators and research institutions. See [PROJECT_SCOPE.md](PROJECT_SCOPE.md) for scope, source priorities and rights controls.

NROKS is an independent research initiative. It is not an official product or interpretation of any source organization.

**Current status:** Architecture and implementation instructions only. This repository scaffold is not an operational application.

## Start with these files

| File | Purpose |
|---|---|
| PROJECT_SCOPE.md | NROKS identity, scope, source priorities and rights controls |
| AGENTS.md | Mandatory coding-agent session instructions |
| MASTER_PROMPT.md | Complete implementation instructions |
| ARCHITECTURE.md | 25-section reference design and appendices |
| REQUIREMENTS.md | Initial requirement register with permanent IDs and acceptance criteria |
| TRACEABILITY_MATRIX.md | Links from requirements to implementation and test evidence |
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

Open the folder in an AI coding environment. Give it MASTER_PROMPT.md and ask it to follow AGENTS.md. The first task is TASK-000. For subsequent sessions use CONTINUE_PROMPT.md. Preserve the architecture baseline; divide work, not scope. No external spending is authorized by the example budgets.

## Repository and development status

This public repository is hosted at https://github.com/aliakgoz/IAEA_concept_space. The repository slug is retained for continuity.

Clone it to begin development:

```sh
git clone https://github.com/aliakgoz/IAEA_concept_space.git
cd IAEA_concept_space
```

No license is selected. Review ownership and licensing before distributing software or importing and redistributing publications. No external spending is authorized by example budgets.
