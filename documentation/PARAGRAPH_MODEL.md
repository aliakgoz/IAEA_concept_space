# Finding related paragraphs by meaning

The test asks two different questions. Can an encoder connect two paragraphs without a list of subjects? Can it associate a paragraph with a named concept? Both tests use full bodies from one original English NROKS PDF. Neither uses a search question or a keyword match to rank a result.

## Evidence and inputs

The [56 paragraphs](../evaluation/paragraphs_en_v1.txt) and [reference labels](../evaluation/paragraph_targets_v1.json) were fixed before scoring. The authors wrote the examples with the 20 existing profiles in mind. This is a development test. It cannot estimate performance on publisher documents.

The controller renders the source as a 14-page PDF, imports it through the native reader and verifies the current English revision, model permission, reader grant, original bytes and page status. The controller keeps 167 physical line references. It checks the complete body of each paragraph against a digest of the original text. Seven paragraphs have a sentence boundary at a line break. In these cases the controller can include adjacent unnumbered prose under the same heading on the same page if the complete body matches. It fails on a mismatch. This method needs confirmed source spans. It does not resolve unknown PDF boundaries.

The worker accepts only the frozen body sequence. It gets no numbers, headings, database secrets, target file contents or questions. It disables network access before the model runtime loads. The controller rechecks the source and access before returning results.

1. BGE-M3 encodes the 56 paragraphs. Cosine similarity ranks the 55 other paragraphs for each one. The worker calculates all 1,540 distinct pairs before it encodes any concept profile. Two paragraphs form a mutual pair when each is the other's nearest neighbour.
2. BGE-M3 encodes the 20 English concept profiles separately. Each paragraph retrieves its five nearest profiles. The local BGE reranker v2 M3 scores the profile as the query and the full paragraph as the passage. This produces 280 scores. Neither score is a probability of correctness.
3. The evaluator checks the input order, model versions, receipts and matrices. Only then does it open the reference file. A reference match requires one shared topic. The multiple-topic measure counts every expected link. A paragraph can have several useful interpretations.

## Observations

| Measure | Cosine | Reranked |
| --- | ---: | ---: |
| At least one target first, out of 48 | 44 | 43 |
| At least one target in the first three, out of 48 | 47 | 46 |
| Target links in the first three, out of 56 | 54 | 53 |
| Both topics in the first three, out of eight | 7 | 7 |
| Target links in the shortlist, out of 56 | 55 | 55 |

None of the 48 bodies contains its full expected concept name. Reranking fixed three first choices and lost four. Keep both rankings visible. A larger model or more compute alone does not resolve this difference.

Without profiles, the closest other paragraph shared a reference topic 48 times in 56. The first three contained a match 52 times. The 16 mutual pairs all shared a reference topic in this small set. The remaining 24 paragraphs did not have a mutual partner. This is an exploratory observation on the same examples, with no acceptance threshold.

Eight bodies cover four subjects absent from the profiles. Six found their peer first and seven found it in the first three. All eight still get profile suggestions. They are excluded from the 48 in-scope cases. No detection of missing concepts, naming of new concepts or expert verification is implied.

- Paragraphs 5.3 and 7.1 describe heat in fresh concrete in different words. The model paired them in both directions without a profile for cement hydration.
- Paragraph 5.4 concerns effort proportional to risk. It missed the graded approach profile in all five slots but found paragraph 10.1 first.
- Paragraph 1.2 missed the other seismic example in the first three. A shared term or a related subject can distract the model. Paragraph 2.2 retrieved 1.2 in the first three.

## Reproduce the run

Use the repository's [local test services](../README.md) and [locked CPU model environment](../evaluation/RETRIEVAL.md). Set ESKU_PDF_PYTHON to the separate PDF interpreter. Run this command with the application interpreter. Use a new result path each time.

```sh
python -m scripts.measure_paragraph_model --models "$MODELS" \
  --worker-python "$SEMANTIC_PYTHON" --checkpoint "$CHECKPOINT" --output measurement.json
```

The [recorded matrices and nine receipts](../evaluation/paragraph_model_en_v1.json) are sufficient for the [CI replay](../tests/test_paragraph_model.py). The application test suite uses no model weights. For a live measurement, use a local private directory for the checkpoint. The first file holds both similarity matrices. Seven more files hold batches of eight paragraphs. A restart checks identities and digests, then computes missing batches. Use the same trusted local directory. A digest cannot authenticate files supplied by another party.

A clean CPU run used 2,926 encoder tokens and 20,309 reranker tokens. A second cold pass reproduced the full score matrices and output digests. Restarting with the matrices and the first three batches kept 120 pair scores and computed 160 more with 11,560 tokens. Opening a complete checkpoint needed no inference. All passes used the same host.

## Next evaluation

Keep this set frozen. Use a separate set with independent judgments, absent topics, different duties and exceptions. Test when to withhold a suggestion. Check paragraph boundaries and permission for each additional source. Do not write suggested matches to the verified knowledge graph.
