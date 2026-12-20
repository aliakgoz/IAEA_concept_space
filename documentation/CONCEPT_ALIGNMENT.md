# Check concept retrieval in both directions

A question can have a good topic match and still lack a supporting paragraph. Keep separate records for the topic search, the source location and any later review of a statement. This development check supplements [the first English question test](CONCEPT_POINTERS.md).

## Compare a frozen set of questions

Prepare a private JSON array of original English questions. Give each question its own wording. Keep expected topics, citations and reference identifiers in a separate file. The local CPU evaluation accepts at most 128 questions and 256 characters per question. Use only inputs approved for this model. Do not copy publication text into the question file.

Use the pinned Linux CPU environment. The process denies network calls before loading the model.

```sh
python -m scripts.measure_concept_alignment --models "$MODELS" --questions questions.json --checkpoint "$RUN"
```

Use a new private directory for each set. Run the same command to continue a stopped evaluation. The tool orders questions by their digest. It stores one dense matrix and one file per group of up to eight questions for cross-encoder scoring. It checks the input identity, model configuration, dimensions, scores and execution receipts. It refuses stale or incomplete results. A digest detects a changed file under trusted local storage. Keep the directory private and protect it against replacement. A file name or digest is not a signature.

The output contains both matrices and model receipts in the checkpoint directory. No question, paragraph or expected label is stored in these files. With the same questions and version, calling `score(model, questions, folder)` returns the full result and can reuse all completed steps. The complete matrix is a bounded evaluation aid. A production search should compare a shortlist first.

For each original question, `evaluation.concept_alignment.evaluate` joins a separately supplied `Reference(question, topic, block)` after scoring. A topic key must match the vocabulary. Use the stable paragraph block ID. One block can support several topics. Each question has one intended topic in this test.

- Sort the 20 profiles by cosine similarity. Record the target rank.
- Rerank the first five. If the target was outside the shortlist, count a miss.
- Compare with a separate ranking using all 20 scores. Do not treat scores as probabilities.
- For a topic, order the question scores in that column. Use the highest score per block. Count the distinct known blocks in the first five. A block that has two questions can occupy only one position. The model always saw the question first. Reusing the matrix in this direction does not measure independent paragraph embeddings.

Avoid presenting an in-house test as independent evaluation. Multiple questions for the same paragraph can increase the chance of retrieval. Measure unsupported requests, confusable concepts, missing evidence and new editions on independent material.

## Search current paragraph locations

Use `infrastructure.topic_search.scan` with a reader, original store, revision, expected file identity, concept profiles and curated clauses. The lookup reads the current English edition under the existing grant. It does not send passages to a model. The following call uses the development vocabulary.

```python
from evaluation.concept_reference import CONCEPTS
from evaluation.topic_queries import TOPIC_CLAUSES, TOPIC_MASKS
from infrastructure.topic_search import scan

report = scan(reader, originals, revision, original, CONCEPTS,
              TOPIC_CLAUSES, masks=TOPIC_MASKS)
```

An eligible block must have a unique printed number, a complete paragraph location and a preceding principle or requirement. Ignore earlier copies of repeated headings in a contents list. Exclude held pages and unresolved locations. Count exclusions by reason. Do not use the resulting count to estimate the total paragraphs in a publication.

The literal baseline compares complete words in the concept label. It ignores case and punctuation inside a sentence. A plural can differ from a singular. A second lookup checks two separate spans in the same sentence with no more than 24 intervening words. The English alternatives are in `evaluation/topic_queries.py`. The lookup reports the matching criterion and a flag for possible restrictions. It does not decide who is bound by a rule. A task such as independent verification can be near a reference to regulatory review without establishing the independence of a regulator. The modifier exclusion applies to the affected topic and leaves evidence for the other topics available.

Recheck the current grant and source location before using a result. No lookup inserts a pointer or an accepted claim. Use `compare` on the same eligible block and topic pairs for both methods. Report found, missed and unjudged pairs independently. The references are incomplete. A new result can be useful, out of scope or incorrect. Precision needs independent judgments on both retrieved and missed cases.

## Checks

```sh
python -m pytest tests/test_topic_search.py tests/test_concept_alignment.py
```

The tests cover sentence boundaries, modifier scope, input changes, interrupted operations, duplicate blocks in the reverse ranking, score validation and withdrawal. They use generated test inputs. Full integration tests require the [disposable services](FOUNDATION_CHECKS.md).
