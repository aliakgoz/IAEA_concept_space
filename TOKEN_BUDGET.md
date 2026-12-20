# Token and computing budget

The source foundation uses deterministic processing. The canonical execution record stores reported token categories and cost when available. The development authorization for paid external calls is zero. The PostgreSQL ledger now checks explicitly authorized external budgets, holds capacity before a single dispatch claim and reconciles a matching execution. The full routing and time-window controls remain in Stage 6. Local compute use is subject to available hardware and permissions. [Durable jobs and external budgets](documentation/DURABLE_JOBS.md)

Source verification jobs persist an external token allowance of zero. The budget administrator can create a budget only under its own principal. The verification worker and indexer have no dispatch access. Structural index replay uses explicit PostgreSQL links and makes no model requests.

Relationship history, review and continuous checks use deterministic code and test fixtures. TASK-001-F made no project model calls and required no provider budget.

TASK-001-G and TASK-002-A use local rules and bibliographic queries. No project model calls, provider reservations or external model charges occurred. The selector accepts a nomination only and does not dispatch a job.

TASK-002-B uses a local native PDF reader and deterministic rules. It made zero project model calls and reserved no provider budget. The process limits are in the [PDF guide](documentation/PDF_IMPORT.md#failure-recovery-and-revision-checks). Repeated imports verify the bytes and reuse a stored layout.

TASK-002-C and TASK-003-A use existing native PDF lines. A new reading order requires no second PDF parse. A query verifies the original object and recomputes the grouping from the stored layout. It accepts up to 256 query characters and 100 returned passages per revision. No project model, OCR or external provider ran.

TASK-002-D limits the batch to 500 entries. It processes one file per transaction, keeps the existing per-file limits and skips committed pairs before opening the file. Checking catalogue readiness makes no acquisition requests. This path has no OCR, model dispatch or provider reservation.

TASK-002-F compares verified reading orders locally. It processes changed clauses with the controlled grammar and records the affected graph versions. Moved or reflowed evidence does not require another extraction. TASK-003-B repeats 24 queries in two literal search modes with at most five returned passages per query. No external model requests, provider reservations or OCR ran. The development fixture disallows AI processing.

TASK-002-G uses two deterministic PDF groupings over the same native statements. It measures bitmap geometry without decoding images for a model. The separate HTML, XML and DOCX worker accepts up to 4 MiB per file and 4096 captured blocks. Each verified read runs locally against one authorized original. No OCR, AI calls or external budget reservations ran.

## Runtime controls

- Use a common provider/model registry and configured limits for request context, input/output, request rate, concurrency, minute/hour/day/month tokens, and currency cost. Separate interactive and background pools. Track cached and other billable categories when reported.
- Before dispatch, estimate the complete prompt, output limit and cost; atomically reserve budget. On completion reconcile actual usage; retain reservations for unknown outcomes until reconciled. Retries consume budget and must not bypass limits. Persist all ledger entries and idempotency keys.
- Defer insufficient-budget tasks without losing state. Resume when the period resets or authorized budget increases. Use local processing and supported batch APIs when suitable. Do not bypass restrictions by switching providers.
- Route level 0 deterministic, level 1 local embedding/reranking, level 2 economical LLM, level 3 advanced reasoning. Choose the least costly method that meets quality and privacy criteria.
- Build task contexts from precise source records and dependency references. Bound context and output sizes. Split tasks, persist intermediate results and preserve evidence. Never rely on conversation history as memory.
- Cache by source/input hash, prompt version, model version, parameters, permissions and configuration. Invalidate on relevant change. Do not share cached content across unauthorized contexts.
- Priority considers novelty, uncertainty, information gain, technical importance, user demand, waiting age and cost. Reserve capacity for aging tasks; cap exploration fan-out and recursive depth. Monitor queue stability.

## Configurable planning example (not an authorized budget)

1,000 documents × 30,000 tokens × 3 analysis multiplier × 20% external share = 18 million estimated external tokens. At 2 million/day the theoretical lower bound is 9 days, excluding queue delay and other bottlenecks. Example allocation: ingestion 35%, discovery 25%, consolidation 20%, validation 15%, interactive 5%. Actual limits, prices and allocation require owner configuration and measurement.

## Development AI budget

Read durable project files at each session. Work in small verifiable tasks; record completed outputs, tests, pending work and exact next steps. Stop at a coherent checkpoint before context limits. Never silently remove requirements or repeatedly regenerate implemented modules. Do not claim a scheduled job will run unless it is actually configured in an authorized environment.

## Ledger template

| Date | Task ID | Provider/model/version | Reserved tokens/cost | Actual input/output/cached/other | Actual cost/currency | State | Evidence |
|---|---|---|---|---|---|---|---|
| — | — | — | — | — | — | No executions | — |

## English retrieval measurement on 2026-12-19

The paired benchmark used 499 encoder tokens and 2,942 pair tokens per run, excluding padding. The recovery probe ran separately, including one deliberately interrupted process. A zero external inference charge excludes hardware, storage, network and power. No rental was started. Price by accepted work including startup, retries, storage and read-back. Keep a separate limit on each session. [Measurement and recovery](documentation/SEMANTIC.md)

## Preflight on 2026-12-18

TASK-002-H measured 248 input tokens including special tokens for 18 numbered test paragraphs, without padding, queries or model inference. [Workload record](evaluation/workload_v1.json). No publisher full text was tokenized. For approved workloads, report exclusions and overlength spans. Do not extrapolate this synthetic rate to 1,518 inventory entries. Public metadata refresh used no model budget. The paid dispatch allowance remains zero.

## Controller recovery on 2026-12-18

The [offline CPU test](documentation/WORKER_RECOVERY.md) used 111, 112 and 25 input tokens for the three committed outputs. The independent reference used 248 more. A final replay computed zero inputs. This is the accounting for one measured experiment. The controller charged the simulated upper bound of 18,000 millionths of USD per attempt at 360,000 millionths per hour and 180 seconds per attempt. The 54,000 total is a test ceiling. Actual external charges and paid authorization remained zero. Counters persist per job across invocation windows. Separate limits apply to issued tokens, attempts, retry count, elapsed time and price. Provider billing, storage, transfer, idle costs and shared budgets still need a separate check.

## IAEA hierarchy review on 2026-12-18

TASK-002-K reconciled bibliographic records locally and checked the official English resources by HTTP headers. No IAEA publication entered the model pipeline. The 185 publications and 681 language listings are not token counts. Retain separate edition and permission checks before measuring any future workload or scheduling paid infrastructure.

## Local personal search on 2026-12-18

The 16-edition run used native text and deterministic comparisons. It consumed no model tokens and no rented GPU hours. The 79,101 native lines, 65,032 reading blocks and 168,675 term-page pairs are different units. None is an estimate of a billable workload. Restrict future model tests to eligible inputs.

The [guide follow-up](documentation/GUIDE_REVIEW.md) used no model inference. Its 2,506 physical pages and 85,146 reading blocks cannot determine a paragraph or token budget. Measure the selected model and actual paragraph boundaries separately.

## Independent restore on 2026-12-19

The [separate CPU drill](documentation/PORTABLE_RECOVERY.md) issued 248 tokens in three charged local attempts. The first two attempts remained in the recovered ledger including the unconfirmed reply. The simulated hold was 54,000 millionths of a dollar. A separate uninterrupted reference was used for comparison. The provider rehearsal tests one-hour and delayed-shutdown assumptions independently. Neither exercise incurred an external charge. No IAEA text was sent to a model.

## Local inference on 2026-12-19

The [recorded NLI experiment](documentation/ENTAILMENT.md) used 1,796 tokens including special tokens over 40 pairs. Its second process reused 13 and computed 27. Audit replay used no inference. A fresh independent repetition used another 1,796 tokens. These counts describe the saved and comparison runs only. Earlier trials, including an interrupted attempt, are separate. The offline profile permits up to 512 tokens per direction and 8,192 per benchmark. It has no external API dispatch or paid authority. Source screening reused the previous 120 ranks with no additional model tokens.
TASK-003-D2 used CPU inference on self-authored English examples only. A full pass used 2,372 input tokens for 96 classifications, 490 for encoding and 2,601 for reranking. Two measured passes used 10,926 input tokens. Checkpoint replay required no model. The two guide files used native readers and no project model tokens. No GPU rental, provider reservation or external model charge occurred.

## Direct paragraph evaluation on 2026-12-20

The [direct paragraph measurement](documentation/PARAGRAPH_MODEL.md) used 23,235 local input tokens per cold run. Two passes and a partial restart used 58,030 tokens in total. The restart reused both similarity matrices and three ranking batches. Replaying a complete checkpoint required zero new calls. No external model charges occurred.

## Cross-document experiment on 2026-12-20

The [cross-document experiment](documentation/CROSS_DOCUMENT.md) used 3,309 encoder and 5,384 paired input tokens. A partial restart repeated 2,331 of the paired tokens. Reopening complete checkpoints required no inference. No external spend occurred.
