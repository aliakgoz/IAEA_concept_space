# Durable jobs and external budgets

## Source verification

Apply migrations 0001 through 0020. Provision separate [reader and worker logins](FOUNDATION_CHECKS.md). Supply the qualified job key, source revision, authenticated reader principal and task queue in a `VerificationJob`. The job record also stores dependencies, priority, a runtime estimate, zero external tokens, the completion check and retry parameters. The repository requires every listed dependency to have succeeded for the same principal. The workflow permits three attempts at up to 120 seconds each. Priority is stored for later scheduling. An older job without these fields uses the version 1 defaults. Call `start_source_verification` with the Temporal client and the reader service connection string or `ServiceDatabase`. It commits the job before starting the workflow and records the Temporal run ID when it is known. An identical retry recovers the original run after a lost start response. A different payload for the same key is rejected.

Run a Temporal worker with `SourceVerificationWorkflow` and both activities on the job's task queue. Create `VerificationActivities` with the worker service connection and the existing S3-compatible original store. The activity checks the principal's revision grant and verifies the original length and SHA-256. PostgreSQL holds the status and verification receipt. Temporal history holds the job ID. The workflow allows up to three activity attempts for transient errors.

## Local embedding control

Use the [offline recovery procedure](WORKER_RECOVERY.md) for a single authorized embedding revision. Its simulation limits do not grant or consume an external budget. The local encoder receives no database account. Temporal orchestration of this stage remains open.

## External budget ledger

Use `BudgetLedger.register_budget` from a trusted budget-administration connection to authorize a provider and model version with a token limit and a decimal cost limit in one currency. The scope is the named budget and its model. The default development state has zero authorized external spend.

Call `reserve` with a unique attempt key and the estimated token and monetary use. Reservations include recorded charges and current holds in the limit check. Repeating an identical request returns the existing reservation. Before dispatch, use `claim_dispatch` on a dedicated idle database connection. Dispatch once when it returns the authorized model. A genuine new provider attempt needs a new reservation. Release unused capacity while the reservation is unclaimed.

Record provider observations as `ModelExecution` records with the matching reservation ID. Supply the provider's normalized total token count and actual cost when known. Use `reconcile` to replace the hold with recorded use. Unknown outcomes and missing totals retain their hold. Reconciliation records real usage even when the provider exceeds its estimate. Requests and claims that would exceed the resulting limit are blocked. Provider routing and timed budget pools follow in Stage 6.

## Run the integration tests

Use the dependencies in `requirements.lock` and the disposable PostgreSQL and S3-compatible services from the source archive guide. Set `ESKU_TEST_TEMPORAL_CLI` to a local Temporal CLI executable. The workflow test starts a loopback development server twice with the same SQLite persistence file. An injected object-store outage puts the activity into retry. The second worker verifies the original and returns the same workflow run ID.

```sh
export ESKU_TEST_TEMPORAL_CLI="$(command -v temporal)"
python -m pytest -q tests/test_temporal_source_verification.py tests/test_postgresql_budget_ledger.py
```

The checkpoint used Temporal CLI 1.10.2 with Server 1.32.3 and the MIT-licensed Python SDK 1.38.0. The budget tests use synthetic execution observations. [Temporal CLI release](https://github.com/temporalio/cli/releases/tag/v1.10.2) · [Temporal Python SDK](https://pypi.org/project/temporalio/1.38.0/) · [Source archive setup](SOURCE_ARCHIVE.md)
