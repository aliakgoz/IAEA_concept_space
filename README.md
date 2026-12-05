# ESKU — Evolving Semantic Knowledge Universe

A proposed domain-independent AI knowledge infrastructure that continuously learns from documents, develops an ontology, and provides interactive 3D concept exploration with exact source access. IAEA publications are the initial corpus, not the system boundary.

**Current status:** Architecture and implementation instructions only. This repository scaffold is not an operational application.

## Start with these files

| File | Purpose |
|---|---|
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

## Publish to a new GitHub repository

Create a new private repository named `esku` (or a name of your choice). Use GitHub's upload interface or initialize a local Git repository, commit the files, add the new remote and push. If GitHub CLI is installed and authenticated, run from the project root:

```sh
git init -b main
git add .
git commit -m "Initialize ESKU architecture and implementation baseline"
gh repo create esku --private --source=. --remote=origin --push
```

If the folder already contains Git history, skip initialization and commit only when there are changes. Do not force-push or overwrite an existing repository. No license is selected; review ownership and licensing before public release.
