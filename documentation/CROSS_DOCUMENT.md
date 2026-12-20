# Can a model leave a topic unassigned?

This development run asks two separate questions. Does an English paragraph retrieve related text in a different document? When should the system withhold its first profile suggestion? The measured model does not name new concepts, check obligations or approve any link.

## What changed

The calibration set is the frozen [56-paragraph experiment](PARAGRAPH_MODEL.md). The new [test set](../evaluation/cross_document_bodies_v1.json) contains 84 original English paragraphs in three PDFs. Planning notes, field observations and review findings each contain 28 paragraphs. Each document covers all 20 existing profiles and the same eight additional subjects. The authors fixed one primary reference per paragraph before inference. The earlier and later sets share authors. No independent expert assessment has taken place.

A single reader must be able to reopen all three exact documents. The controller checked 189 lines across 21 pages before and after inference, including eight split paragraphs. It refused missing grants and changes to the ordered bodies. The offline model worker took only the original body sequence. It cannot process arbitrary publications in this experiment.

## How predictions work

1. BGE-M3 embeds each body without the profiles. For each paragraph, rank the 56 bodies in the other two documents by cosine similarity. The nearest-neighbour statistics measure this ranking.
2. For each other document, find the nearest paragraph in that document. Keep a connection when the two paragraphs select each other. Form connected groups, leaving isolated paragraphs visible. This step uses only paragraph similarities and document membership. Two members of a group can be connected indirectly. A connected group is a proposal for investigation.
3. Rank 20 English profiles by cosine. The cross-encoder scores only the first choice, once per paragraph. It cannot change that order. This costs 84 paired comparisons.
4. Fit a class-balanced logistic regression on the **previous** 56 examples. A positive case means the original first choice matched at least one expected topic. The classifier uses the highest cosine, its gap over the second cosine and the logit of the paired score. Standardize the inputs on the original set. Use unit L2 regularization on the slopes. At a negative decision margin, withhold the suggestion. Send all other suggestions to review. The margin is not calibrated confidence.
5. Only after prediction, load the new [reference file](../evaluation/cross_document_judgments_v1.json). A complete new group must contain all three references for a missing subject and no other paragraphs. Record the number that also had every profile suggestion withheld. The graph and the classifier can disagree.

## Results on the new set

| Outcome | Count |
| --- | ---: |
| Nearest paragraph in a different document shared the topic | 62 of 84 |
| At least one of the first three neighbours shared the topic | 77 of 84 |
| Expected profile first before withholding | 50 of 60 |
| Expected profile in the first three before withholding | 59 of 60 |
| Withheld where no profile existed | 21 of 24 |
| Correct first choices withheld | 6 of 50 |
| Correct suggestions among those sent to review | 44 of 51 |
| Exact groups for missing subjects | 7 of 8 |
| Exact groups with all three profile suggestions withheld | 5 of 8 |

Of 34 incorrect first choices, the classifier withheld 27. Seven incorrect choices reached review. Four had a different known target and three had no profile. Of 23 connected groups, 19 shared a single reference topic. The other four mixed topics. Fourteen paragraphs remained isolated.

| Document | Correct first choice out of 20 known cases | Known cases withheld |
| --- | ---: | ---: |
| A · Planning notes | 18 | 0 |
| B · Field observations | 15 | 9 |
| C · Review findings | 17 | 3 |

The sample cannot separate document style from other differences between examples. In particular, the first choice for B/2.4 correctly described regulatory independence but was withheld. A/1.4 concerns radioactive decay. It was grouped with its two peers but still sent to the waste profile. A group mixed structural shrinkage with protective barriers. Keep every regression visible. Do not infer an unknown topic from a withheld suggestion alone.

## Reproduction and recovery

Run the following commands in the application environment. Use the same [local services and model setup](PARAGRAPH_MODEL.md). The first command checks recorded results without loading model weights. The second imports three native PDFs and performs inference when a checkpoint is missing.

```sh
python -m evaluation.cross_document
python -m scripts.measure_paragraph_model --transfer --models "$MODELS" \
  --worker-python "$SEMANTIC_PYTHON" --checkpoint "$TRANSFER_CHECKPOINT" --output transfer.json
```

Use a separate directory for this experiment. Keep the first run unchanged. To resume, copy the verified checkpoint directory and choose a new result file. The recorded upper triangle stores the diagonal. The replay reconstructs the other half and checks the score matrices, model revisions, ordered requests and receipts.

A full CPU pass used 8,693 input tokens. A restart kept both similarity matrices and six of eleven comparison batches. It computed 36 more comparisons using 2,331 tokens. The 13 output digests, score matrices and source records matched. A complete checkpoint replay used zero new calls. This measures local recovery only.

## Next step

Use independent reviewers who have not seen the scores. Collect separate judgments for semantic relevance and the identity of the responsible party, action, modality, condition and exception. Include new subjects that appear only once, incomplete groups and similar but incompatible obligations. Hold these results fixed. Use a separate set to test any changed policy. No publisher material or external model budget is needed for this development test.
