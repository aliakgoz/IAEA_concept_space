# From an English question to a source paragraph

A reader can explore a concept without granting a model access to the source. Two steps have separate evidence and separate failure modes.

1. Rank the original English NROKS profiles for an English question. Show a shortlist. A reader chooses a topic.
2. Open proposed references for that topic under the reader's current grant. Check the original PDF and the surrounding material. A reviewer must judge relevance and any claim separately.

## Reproduce the intent test

Use the locked semantic environment and the checked model directory described in [the retrieval evaluation](../evaluation/RETRIEVAL.md). Run from the repository root, with the directory in MODELS. The benchmark requires a new output file.

```sh
python -m scripts.measure_concept_search --models "$MODELS" --output run.json
printf '%s\n' 'Who stays accountable after we hire a contractor?' | python -m scripts.measure_concept_search --models "$MODELS" --question
```

The command runs locally with network access disabled. Supply original English queries only. Each candidate has a stable topic key. The profile contains a label, one description and one alias. Expected labels stay out of model inputs. BGE-M3 ranks 20 profiles by cosine similarity. The cross-encoder bge-reranker-v2-m3 scores the first five. A score is a ranking signal. It does not estimate the probability that a source answers the question.

### Development results

Two CPU runs returned the same rankings and scores. [The first run](../evaluation/concepts_en_v1.json) includes the five candidates in retrieval order, both scores and input and output fingerprints. Each run used 7,568 input tokens. Tests recompute the input fingerprints and counts from the [original English examples](../evaluation/concept_reference.py).

| Measure | Count |
| --- | ---: |
| Questions containing the full expected label | 0 of 22 |
| Correct topic first by cosine similarity | 21 of 22 |
| Correct topic among the first five | 22 of 22 |
| Correct topic first after reranking | 22 of 22 |
| Correct first choices scoring at least 0.5 | 3 of 22 |
| Unsupported questions with a top score of at least 0.5 | 0 of 6 |

Every unsupported question still produces candidates. A cutoff of 0.5 would lose 19 correct first choices. No cutoff or automatic answer is enabled. The same team authored the profiles and prompts. These figures measure only question-to-topic ranking on a small development set. Independently written queries, confusable topics, missing topics, scope and sufficient supporting evidence require separate tests.

## Reopen a subject reference

Use migration 0022 and the existing concept registry. A trusted operator registers the versioned concepts. A reader records an independently selected paragraph with `pointers(..., register=True)`. Use `for_concept(reader, originals, revision_id, original, topic)` after selecting the corresponding profile. It resolves references in one edition and returns checked coordinates. This path never calls the ranking model. It stores no publication text, query, answer or approval.

A selection needs a unique numbered paragraph, an exact first physical page and a preceding numbered principle or requirement. The reader must have access to a current English edition with a checked reading order. Held or unreviewed pages fail. A fingerprint binds the profile, edition, unit anchor, block and ordered line locations. On reopening, a changed reference fails. A repeated registration leaves the stored row unchanged. Withdrawal hides the references. An exported offline copy needs its own access controls.

The unit is a structural locator. Check any preceding conditions, lists, exceptions and footnotes in the PDF before using a paragraph. A topic shared by two paragraphs implies no equivalence between them. A subject pointer remains proposed and cannot create a verified claim, answer, model grant or relation.
