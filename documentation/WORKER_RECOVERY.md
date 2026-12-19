# Recover an interrupted local encoder

The [independent local service drill](PORTABLE_RECOVERY.md) extends this first test. A second physical host and live billing remain open.

## What was demonstrated

On 2026-12-18, a local CPU experiment used the [self-authored PDF](../evaluation/semantic_reference.py) and the pinned BGE-M3 FP32 profile. The controller ran on a single Linux host. The test restored a separate database in the same PostgreSQL cluster and new versioned buckets in the same MinIO instance. It launched a new interpreter without database, object store or index clients. This verifies application recovery on one host. The [saved observations](../evaluation/worker_recovery_v1.json) contain no publication text or service credentials.

| Step | Versioned results in storage | Receipts in PostgreSQL | New paragraphs computed |
|---|---:|---:|---:|
| Pause after batch 1 | 1 | 1 | 8 |
| Force controller exit after the second object write | 2 | 1 | 8 |
| Restore, verify and finish | 3 | 3 | 2 |
| Repeat with zero new attempts | 3 | 3 | 0 |

The restored controller validated both objects, including the second object whose write reply was lost. The second attempt was already in the ledger. One attempt remained. All 18 source anchors matched the [CPU reference](../evaluation/hybrid_en_v2.json). Continuous and resumed dense, sparse and token vectors had a maximum absolute difference of zero for each representation. The test requires identical sparse keys, absolute tolerance 0.00001 and relative tolerance 0.0000001. A second run with the worker-only environment reproduced the output fingerprints. The retained timings include startup and are unsuitable for pricing a corpus.

No IAEA full text entered the experiment. The local worker cannot start a rental or terminate one. A cloud deployment, cross-host transport, independent service failure and GPU precision, capacity and billing still require separate checks.

## Replay on a disposable system

Use the [local service setup](FOUNDATION_CHECKS.md), the separate PDF interpreter and the [pinned model cache](SEMANTIC.md#reproduce-the-measurement). Use Linux x86-64 with CPython 3.12. Set PATH, ESKU_NEO4J_DIST and ESKU_PDF_PYTHON as in the foundation guide. Select two fresh virtual environment paths, a read-only model directory and an unused output path. The controller environment also runs the uninterrupted CPU reference. The second environment needs only the encoder runtime and validation dependencies.

```sh
python -m venv "$CONTROL"
python -m venv "$ENCODER"
"$CONTROL/bin/python" -m pip install --only-binary=:all: --require-hashes -r requirements.lock -r requirements-semantic.lock
"$ENCODER/bin/python" -m pip install --only-binary=:all: --require-hashes -r requirements-encoder.lock -r requirements-semantic.lock
"$CONTROL/bin/python" -m pip check
"$ENCODER/bin/python" -m pip check
"$CONTROL/bin/python" -m scripts.measure_semantic --models "$MODELS" --device cpu --replace-worker --resume-python "$ENCODER/bin/python" --output "$RESULT"
```

The command creates disposable service instances. It does not use a production cluster or import publisher files. It starts a fresh process for each compute window. In the second window the test deliberately exits the controller with code 73. A successful run includes service teardown before the result is exported. Keep the output private until it has been checked. The normal CI suite uses a unit-vector transport probe for faults and grades the recorded CPU measurements without model downloads.

## Use the controller

Back up the structured store, roles and versioned objects. Apply migrations 0001 through 0020. Provision a CONTROLLER login, an independent READER for authorized revisions and private object clients. The controller login can insert and inspect only its own plans, attempts and receipts. It cannot read source records. The trusted application checks the reader's current grant, file rights, status, bytes and reading order. Use separate storage for originals and results. Never give either client or the database credentials to the encoder.

The [internal entry point](../infrastructure/embedding_controller.py) accepts a revision with approved, numbered paragraphs. An operator supplies job_id once and keeps it in durable configuration. Keep the revision, controller and reader principals, model profile, code, limits and batch size fixed. The following names refer to trusted configuration. All amounts in this example are simulated.

```python
from datetime import UTC, datetime, timedelta
from infrastructure.embedding_checkpoint import EmbeddingShards
from infrastructure.embedding_controller import Limits, Window, run_local

limits = Limits(batch_seconds=180, attempts_per_batch=2, attempts=3, tokens=248,
                max_rate=360000, cap=54000)
window = Window(expires=datetime.now(UTC) + timedelta(minutes=18),
                idle_seconds=45, rate=360000, max_new=1)
progress = run_local(controller, reader, originals, revision_id,
                     EmbeddingShards(checkpoint_client, private_bucket),
                     job=job_id, limits=limits, window=window,
                     models=model_root, device="cpu", interpreter=worker_python)
```

1. Start with the [approved preflight](ACQUISITION.md#measure-before-dispatch). A missing body, ambiguous numbering, replacement character or oversized input requires review. The supported sample excludes three headings. Completion counts only the eligible numbered paragraphs.
2. One controller holds a session lock on the revision. The plan includes the source, reading profile, measured inputs, worker code, model and device fingerprints. Each attempt commits before inference. A missing acknowledgment does not refund its allowance.
3. The [local encoder launcher](../infrastructure/local_encoder.py) packages a fixed list of Python modules and starts an isolated interpreter with a temporary working directory. A local socket pair carries a bounded text batch, ticket, model version and monotonic deadline. There is no remote listener. The worker verifies the five encoder files and cannot load an unverified ranker through this adapter. The response must match the ticket, inputs, encoder version, length, precision and token counts. The worker exits on idle timeout, deadline or disconnect.
4. The controller rechecks authorization, writes a conditional versioned result, reads it back and records its hash, object version, count and execution. A repeated run rebuilds the evidence from the original and compares each receipt. A new storage version after a restore is acceptable only with the same content and execution. A missing confirmed object or changed data stops the run. Restore a known good version and investigate before trying again.
5. Set max_new to zero to audit existing batches without new computation. A missing receipt can still be added for a verified object. The audit stops at the first missing, unconfirmed batch. To continue after a pause, use the same job ID with a new window and enough time. Avoid concurrent starts. At a permanent job limit, review the ledger before authorizing any new work. Never change the ID to bypass a limit.

The trusted controller owns the launch paths and local account. A clean child environment reduces accidental credential exposure. The process shares the host account and filesystem. Restrict filesystem access, process inspection and network egress independently for any remote work. A privileged storage writer must be trusted, especially for an object written before the first database receipt.

## Budget and recovery limits

The simulation counts integer millionths of USD. A new attempt reserves the ceiling of the offered hourly rate times the batch timeout divided by 3,600, plus the configured overhead. The fixture reserves 18,000 per attempt and 54,000 in total. Measured external cost is zero. The hold covers the full configured attempt even on failure. A process timeout can leave a reserved attempt with no result. A retry consumes another allowance. The job also enforces token, attempt and per-batch retry limits. An expired or short window, excessive price or exhausted limit stops new work. Already committed data remains readable under current permissions.

These controls apply to one local plan. Provider billing controls and shared pools require separate integration. Actual charges can include boot, idle time, storage, network transfer, billing increments, taxes and termination delays. The [external ledger](DURABLE_JOBS.md) remains separate. No provider payment authority is enabled.

For a real outage, keep the old database offline before resuming a restored copy. Reconcile grants, withdrawals, active reservations, backup timestamps and every object version first. A stale ledger can omit recent attempts. A missing or damaged backup can lose work. Protect independent encrypted backups of the source manifest, originals, object receipts, PostgreSQL history, roles and model files. Test restoration on the selected storage and second host before depending on it. TASK-003-E2 and TASK-003-E3 track these limits. No automated scheduler or remote connection runs in this checkpoint.
