# Candidate screening and two-way entailment

## TASK-003-D1 on 2026-12-19

The [search experiment](SEMANTIC.md) selects passages. The [screen](../core/source_traceability/entailment.py) checks explicit constraints. The separate inference experiment evaluates complete assertions. Only self-authored material entered the model. No outcome creates an atom, approved relation or regulatory answer.

### Search questions

Replay the [24 English queries](../evaluation/semantic_reference.py) against the five [recorded candidates](../evaluation/hybrid_en_v2.json) per query. The evaluator checks the original file and search fingerprints. The screen receives the query and one paragraph. It cannot read the expected answer, query category or score. Grade the first result only to preserve the previous comparison. No substitution of lower ranks.

| First candidate retained for inspection | Supported first hits out of 16 | Unsupported first hits out of 8 |
|---|---:|---:|
| Score of at least 0.5 | 13 | 5 |
| Same score cutoff plus mismatch screen | 13 | 0 |
| Mismatch screen on all first hits | 16 | 2 |

Cases 18 and 22 change modality. Cases 19 and 20 attach a duration to the wrong object. Case 21 changes the exception. With no score cutoff case 17 changes the actor and action. Two unrelated questions, 23 and 24, have no explicit mismatch that this screen can identify. Keep both unresolved. A fragment or question often lacks a complete proposition. A clear screen does not establish support.

[Review and reopen](../infrastructure/semantic_review.py) take a trusted reader and original store. Supply a Request with the exact revision, a phrase and up to five ranked paragraph numbers. The service reads the verified current edition with reader and model permission. It preserves order and returns numbered lines, heading paths and any attached note anchors. A page hold, attached note or oversized item prevents screening. Unreviewed pages have no affirmative quality decision. No model is invoked here.

Store the receipt JSON privately. It contains the phrase and source identifiers. Reopen reconstructs the same evidence, checks the current authorization again and compares the receipt. Reordering a candidate, changing the query or changing the review policy invalidates reuse. This digest detects mismatches with a trusted record. It does not authenticate arbitrary input. [Service tests](../tests/test_semantic_review.py) verified 120 positions against stored page, line, box, block and statement IDs. They cover recovery of a selection from a database backup, a late withdrawal and a missing reader grant.

### Complete claims

The current English v2 set replaces pair 8 with a passive construction. The preceding commit preserves the original evidence. The [40 development pairs](../evaluation/inference_reference.py) and minimum score of 0.80 were fixed before measurement. Each pair supplies text and separately declared context. Run the classifier in both directions. It receives only the two sentences. No question is rewritten into an assertion. Both directional scores must reach the minimum for the corresponding label. Use two entailments for an equivalence suggestion, two contradictions for a possible conflict, and an entailment with reverse neutrality for one-way support. Otherwise hold the pair.

The [context check](../core/source_traceability/entailment.py) binds each vote to the input order, statements, revision and model profile. It compares the edition, jurisdiction, authority, document status, applicability, section and definitions before a suggestion can pass. Missing metadata requires review. The supported English clauses retain the actor, object, qualifiers, conditions, exceptions, polarity, modality and ordered decimal values with case-sensitive units. A possible conflict also requires opposite polarity for the same mandatory action. Different contexts alone never establish a conflict. Unsupported constructions go to review. Alternative wording of a verb can still produce a false suggestion. A human must review evidence before use.

| Decision on the same pairs | Model only | With checks |
|---|---:|---:|
| Expected category, including expected holds | 22 / 40 | 35 / 40 |
| False equivalence suggestions | 8 | 0 |
| False conflict suggestions | 9 | 0 |
| Incorrect directional suggestions | 1 | 0 |
| Held for inspection | 7 | 27 |

The checked run suggested seven of eight expected equivalences and all six expected conflicts. It held the active-to-passive pair and all four directional examples. The other 22 holds matched the reference. These counts describe a small development set with deliberately different metadata. They do not measure independent accuracy. Test additional domains, definitions, passive voice, opposite verbs, one-way implications and complex exceptions on a new set before calibration. No IAEA text was used.

## Offline reproduction

Use a dedicated Linux x86-64 interpreter with CPython 3.12 and libseccomp.so.2. Install [the isolated validation lock](../requirements-encoder.lock) and [the CPU runtime lock](../requirements-semantic.lock). Place config.json, tokenizer.json and onnx/model.onnx from the [pinned model revision](https://huggingface.co/MoritzLaurer/mDeBERTa-v3-base-mnli-xnli/tree/8adb042d524ecd5c26d3e3ba0e3fbcf7e2d0864c) in one read-only directory, with the graph named model.onnx. The model card lists MIT. No weights are distributed. The adapter checks file hashes, label order, versions and graph outputs. It requires FP32 logits. It does not infer the precision of the original training weights.

The [process filter](../infrastructure/offline_process.py) blocks socket creation and related operations before ONNX Runtime loads. The adapter also calls [disable_telemetry_events](https://onnxruntime.ai/docs/api/python/api_summary.html#onnxruntime.disable_telemetry_events). An early run stopped when a runtime telemetry connection was blocked. The recorded benchmark was rerun from empty storage with both protections. Use a trusted interpreter, filesystem and model directory. The filter is process-wide and does not isolate local files. Never run it in a database or web server process.

```sh
umask 077
python -m pip install --only-binary=:all: --require-hashes -r requirements-encoder.lock -r requirements-semantic.lock
python -m pip check
python -m scripts.measure_entailment --models "$MODEL_DIR" --checkpoint "$RUN/pairs" --output "$RUN/full.json" --max-new 13
python -m scripts.measure_entailment --models "$MODEL_DIR" --checkpoint "$RUN/pairs" --output "$RUN/full.json"
python -m scripts.measure_entailment --models "$MODEL_DIR" --checkpoint "$RUN/pairs" --output "$RUN/replay.json" --max-new 0
cmp "$RUN/full.json" "$RUN/replay.json"
```

Use a new private run directory. Keep model weights outside the repository. The opt-in command accepts no custom document or network settings. Each complete pair has an atomic record and a matching execution. On restart it verifies records before loading the model. An unfinished pair can require another calculation. Use one writer. The token cap covers committed results and the current invocation. This is a local experiment and provides no paid retry accounting. The full replay requires no weights.

The [saved run](../evaluation/entailment_en_v2.json) used 1,796 input tokens across 80 directional classifications. Resumption reused 13 pairs and computed 27. Replay reused all 40 and reproduced the entire file. A separate fresh computation matched both distributions on all 40 pairs. The two executions have distinct times and identities. Ordinary CI regrades recorded outputs without downloading a model. The [D2 comparison](TRANSFER.md) retains these observations and reports the subsequent regression. TASK-003-D3 covers controlled extraction and durable review.
