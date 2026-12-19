# Local candidate retrieval and interruption test

## English benchmark on 2026-12-19

The [original literal comparison](../evaluation/RETRIEVAL.md) has no model permission. Its PDF, queries and results stay separate. The [new development set](../evaluation/semantic_reference.py) uses 18 self-authored numbered paragraphs and 24 permitted search phrases. It contains no IAEA text. The PDF, queries, targets and protocol have a combined fingerprint. The paired run uses the same reader grant and revision for every method. Only numbered paragraphs enter this experiment.

[Saved results](../evaluation/hybrid_en_v2.json) include native evidence IDs, boxes, ranks, exact scores, token counts and successful local execution records. A second CPU run reproduced all cases. This is a development comparison. Independent English cases and publisher evaluations are open. The English v2 queries replace cases 9–12 and 24. The source edition, anchors, targets and protocol are unchanged. Both measurements used the same pinned weights. Compare the unchanged cases separately. The 19 unchanged queries retained identical scores.

| Method | Correct first of 16 | Target in first five | Returned a candidate for unsupported requests out of 8 |
|---|---:|---:|---:|
| Literal | 8 | 8 | 0 |
| Dense HNSW | 16 | 16 | 8 |
| Sparse lexical | 12 | 15 | 8 |
| Token MaxSim | 16 | 16 | 8 |
| Fused | 15 | 16 | 8 |
| Cross-encoder | 16 | 16 | 8 |
| Top score at least 0.5 | 13 | 13 | 5 |

The cross-encoder restored one first hit after fusion. Dense retrieval alone already reached 16. One query received an explicit reference candidate. No independent gain from the graph was established. The 120 dense neighbors also appeared in exact search. A small index cannot establish large-corpus recall or GPU speed.

The 0.5 boundary is a diagnostic. It missed three supported requests and accepted the wrong scope or obligation, duration, object, exception or modality in cases 18 to 22. Keep exact source evidence available for review. Never use this value to accept equivalence, contradiction or a regulatory answer. No knowledge atoms were created.

## Reproduce the measurement

Use a disposable Linux x86-64 host and CPython 3.12. Set up the [six test services](FOUNDATION_CHECKS.md) and the separate PDF interpreter. Use a fresh virtual environment. Obtain pinned artifacts only from the following revisions. Verify license and processing permission for the target environment. Keep weights outside the repository.

| Destination | Pinned source | Files |
|---|---|---|
| encoder | [BAAI/bge-m3](https://huggingface.co/BAAI/bge-m3/tree/5617a9f61b028005a4858fdac845db406aefb181) | Copy model.onnx, model.onnx_data and tokenizer.json from onnx. Copy sparse_linear.pt and colbert_linear.pt from the root. |
| ranker | [ONNX community conversion](https://huggingface.co/onnx-community/bge-reranker-v2-m3-ONNX/tree/6f5ff65298512715a1e669753bc754d2bc8f367b) of [BGE reranker v2 M3](https://huggingface.co/BAAI/bge-reranker-v2-m3) | Copy model.onnx and model.onnx_data from onnx. Copy tokenizer.json from the root. |

The upstream encoder model card lists MIT and the base reranker lists Apache-2.0. Preserve applicable notices and check the conversion separately before distribution. The [adapter](../infrastructure/bge.py) checks all eight SHA-256 values before loading either graph. Use a trusted read-only mount. The graph computations and saved vectors use FP32. The two supplied linear projections originate in FP16 storage. Read only their fixed raw tensor members, expand to FP32 and never load a Python pickle. A cast cannot recover precision missing in the original coefficients. Reject overlength requests above 512 tokens. Hold complete source spans for reviewed segmentation.

```sh
python -m pip install --only-binary=:all: --require-hashes -r requirements.lock -r requirements-semantic.lock
python -m pip check
python -m scripts.measure_semantic --models /absolute/path/to/model-cache --device cpu --output /tmp/local-benchmark.json
```

The last command requires a new output path. It starts and stops disposable services, terminates a test child after a confirmed object write, verifies a restart and measures each search channel. Never point the harness at production. Ordinary CI grades the frozen record and runs service and integrity probes without models. To repeat inference, run this opt-in command explicitly.

A separate experimental profile uses requirements-semantic-gpu.lock in place of requirements-semantic.lock in a clean environment. Use the matching ONNX Runtime CUDA and cuDNN libraries on the host. The wheel hashes and dependency resolution were checked. No GPU inference was measured. Pass `--device cuda` explicitly. The runtime must activate the CUDA provider, disable TF32 and refuse CPU fallback. Unsupported graph placement can prevent startup. Projection postprocessing runs on the host in FP32. Compare each rank, false match and evidence ID with the CPU run. Validate fresh vectors and memory on a representative sample before a paid batch. The two profiles have separate version IDs.

## Retrieval

1. Validate the grant, model rights, current revision and original. Resolve the ordered evidence. Recheck authorization before each model stage and before returning results.
2. Use a temporary TLS Qdrant collection for one revision. Index 1,024-component dense vectors with HNSW. Require an indexed collection before approximate search. Compare the same inputs with exact dense search. Run sparse and exact token MaxSim searches separately. Keep text and credentials out of the index.
3. Resolve one hop from literal hits and the first two approximate hits. Follow explicit local paragraph numbers only. A reference conveys no semantic assertion. Fuse five ranked lists with reciprocal rank constant 60. Rerank the best five pairs per query and return native evidence. Delete the disposable index in a finally block.
4. Retain execution records with the test result. External API cost was zero. Elapsed times include graph setup, so these values are unsuitable for capacity estimates.

## Restart boundary

The [batch iterator](../infrastructure/embedding_checkpoint.py) runs on a trusted controller. Use a private, versioned S3-compatible checkpoint bucket separate from source objects. Verify conditional writes, checksums, version IDs and restoration with the actual endpoint first. The [local controller](WORKER_RECOVERY.md) now runs a separate encoder process. A remote protocol is still required. Never give the rental host general database or bucket credentials.

- Keep the source manifest, revision ID, model and device profile, reading order and batch size fixed. A different model or evidence path has a different key. A controller can set max_new to a small count to pause between writes or zero to audit existing work.
- Save complete FP32 batches with the execution record and SHA-256. Re-read each object before accepting it. Recheck the grant before reading a batch, before inference, before committing, and before returning a result. The trusted store must protect metadata and payloads from replacement. Checksums alone do not defend against a malicious writer.
- In the local process test, the first process exited with code 73 after storing eight results and before the write returned. A fresh model reused eight and evaluated ten. Three object versions covered 18 paragraphs. Each dense, sparse and token result matched a fresh run with absolute tolerance 0.00001 and NumPy relative tolerance 0.0000001. Other checks cover corrupt storage, withdrawal, paused runs and incompatible versions.
- The follow-up test restores into a separate database and buckets on this host. The new controller rejects concurrent starts on a revision. Loss of a physical host, provider credentials, replication, provider shutdown and recovery of all later processing stages remain untested. A single uncommitted batch per serial worker can require recomputation. Retain independent, encrypted, tested backups of source objects, checkpoints, manifests and the PostgreSQL log. Derived indexes can be rebuilt.

## Before renting capacity

Prepare authorized editions and token counts on CPU. Select representative short, long and difficult passages. Keep digital text native. Reserve OCR for a reviewed exception. Validate only synthetic inputs until rights cover the edition and processing location. Use external state, expiring job access, a fixed spend limit and an idle shutdown. Stop dispatch before terminating the worker and reconcile externally stored receipts. Prove recovery on a new host. Compare accepted paragraphs per billed hour, cold start, failed attempts, peak memory, transfer, storage and total cost per thousand accepted paragraphs. Benchmark extraction, embedding, reranking and human validation separately. Keep corpus progress by edition, stage and exact input fingerprint.
