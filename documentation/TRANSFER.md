# English semantic transfer checks

## What changed on 19 December 2026

TASK-003-D2 tested whether the [earlier approach](ENTAILMENT.md) works on new sentences. Project authors supplied the examples and expected decisions. The [48 pairs and 20 questions](../evaluation/transfer_reference.py), [comparison policy](../core/source_traceability/support.py) and decision thresholds were fixed before scoring. No assertion or question was reused from the earlier set. The questions still refer to the same 18 project-written paragraphs. There was no independent expert review or test on IAEA text. Keep both sets for regression tests. Use new material for future evaluation.

## Assertion pairs

Run the pinned local classifier on the original assertions in both orders. Require the leading class in each direction to reach 0.80. Compare that result with a separate check on authority, edition, jurisdiction, definitions, applicability, section, status and revision. Check the actor, action, object, modality, negation and qualifiers. The comparison can suggest a relation only if the two results agree. All other pairs stay on hold. No suggestion changes a graph.

The comparison accepts an explicit passive agent for selected transitive verbs. It permits one change at a time for a positive duty. It checks a stated inspection frequency, an added condition or an explicit duration with the same unit. It uses decimal values and preserves open and closed bounds. It performs no unit conversions or chained deductions. A narrower duration can imply a broader one. The reverse need not hold. The check requires matching predicates, so it can also reject valid paraphrases.

| Decision method | Correct on 48 new pairs | Incorrect suggestions | Valid links held | Correct one-way links out of 10 | Correct on 40 earlier pairs |
|---|---:|---:|---:|---:|---:|
| Classifier alone | 21 | 25 | 2 | 2 | 22 |
| Earlier D1 policy | 30 | 0 | 18 | 0 | 35 |
| Rule alone, diagnostic only | 46 | 0 | 2 | 10 | 37 |
| Agreement required | 38 | 0 | 10 | 2 | 34 |

A correct decision includes a required hold. In the [recorded run](../evaluation/support_en_v1.json), 24 pairs required a hold and 24 had a relation. Agreement preserved all 24 required holds. It suggested eight equivalences, four conflicts and two one-way relations. The 14 suggestions matched this small reference. No general precision estimate follows from this result.

- Cases 9 and 10 use different verbs. The rule did not establish equivalence.
- Cases 15–20 use durations and 21–22 use conditional duties. The rule found the direction. The classifier did not confirm it. Keep the rule result available to the reviewer.
- On the earlier 40 pairs the new policy recovered cases 8 and 16 but lost cases 2–4. The other missed cases were 15, 17 and 18. Preserve the earlier scores. Test scoped verb equivalence on new material before changing the rule.

## Questions and source evidence

On the [20 questions](../evaluation/questions_en_v1.json), literal matching found no exact query. Fusion placed the target first for nine of the ten answerable questions. Reranking placed it first for all ten. All ten also passed the diagnostic 0.50 cutoff. Two of ten unanswered questions passed it as well.

| Question | First paragraph | Score | Missing evidence |
|---|---|---:|---|
| 15 | 2.1 | 0.8816 | The duty to photograph labels supplies no count. |
| 16 | 3.3 | 0.8442 | A review duty supplies no audit date. |

A rank measures relevance. The [review service](../infrastructure/semantic_review.py) keeps questions in `answer_review` unless a stronger hold applies. It does not infer that a passage supplies an answer. The question detector is a conservative English heuristic. Earlier questions 23 and 24 remain unresolved. No answer was generated.

The integration test reopened the five candidates per new question and checked all 100 positions against the ordered source lines, page numbers, statement identifiers and boxes. It also reopened the two earlier unresolved cases. A new receipt binds the request, revision, evidence, controls and disposition. A pair comparison requires distinct full passages, matching heading paths and active grants. The caller remains responsible for verified context and model provenance. The 48 sentence pairs have synthetic identifiers and are a separate experiment from the PDF evidence tests.

## Reproduce

Use the locked CPU environments and the pinned assets in the [inference guide](ENTAILMENT.md) and [search guide](SEMANTIC.md). Set `RUN` to a fresh private directory. Set `NLI` and `BGE` to the respective local asset directories. Use a single writer.

```sh
umask 077
python -m scripts.measure_entailment --transfer --models "$NLI" --checkpoint "$RUN/pairs" --output "$RUN/full.json" --max-new 17
python -m scripts.measure_entailment --transfer --models "$NLI" --checkpoint "$RUN/pairs" --output "$RUN/full.json"
python -m scripts.measure_entailment --transfer --models "$NLI" --checkpoint "$RUN/pairs" --output "$RUN/replay.json" --max-new 0
cmp "$RUN/full.json" "$RUN/replay.json"
python -m scripts.measure_semantic --transfer --models "$BGE" --device cpu --output "$RUN/search.json"
```

The second pass reused 17 pairs and computed 31. Replay used all 48 records and reproduced the file byte for byte. A separate computation reproduced all 96 directional distributions. A second search run reproduced all rankings, scores and evidence positions. New executions have distinct identifiers and times. [Automated checks](../tests/test_transfer.py) regrade the saved results without downloading weights. No paid GPU was used.

## Open work

Keep review records private. TASK-003-D3 must persist disagreements with source context, support withdrawals and test answer evidence on fresh examples. Measure independently reviewed coverage and precision before making any production claim. The present checks do not implement corpus-wide concept extraction.
