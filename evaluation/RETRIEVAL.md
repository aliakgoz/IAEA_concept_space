# Literal retrieval baseline

The development set uses a self-authored, three-page archive procedure. It measures retrieval of intended evidence. It does not measure nuclear domain accuracy or validate a model. The fixture grants deterministic local processing only. Do not route it to a model. Use separately authorized inputs for model evaluation and identify differences in the evaluation population.

## Fixed inputs

The [reference file](retrieval_reference.py) defines 24 query IDs, the exact PDF, expected paragraph numbers and optional paragraph filters. It includes eight requests where no hit is expected. Each set of four requests tests one property. The [original run](literal_v1.json) records the revision UUID, citation UUID, PDF and query digests, expected labels and returned paragraph numbers. The [reproduction test](../tests/test_retrieval_baseline.py) pins both digests. Use a new version when changing a question, label or input.

The [measurement code](retrieval_baseline.py) uses a real reader grant and verifies each returned line against the original. It checks at most five results per query. A positive query is missed if none of its intended paragraphs appear. A negative query produces a false answer if any paragraph appears. Passage counts sum the query-level matches, so the same paragraph can count once per request. Precision uses the returned count as its denominator. Recall uses the expected count.

## Results on 2026-12-18

| Metric | Literal substrings v1 | Numeric boundaries v2 |
|---|---:|---:|
| Positive requests with a correct result | 12 / 16 | 12 / 16 |
| Correct abstentions | 7 / 8 | 8 / 8 |
| Correct passages returned | 13 | 13 |
| Extra passages returned | 3 | 0 |
| Passage precision at 5 | 13 / 16 | 13 / 13 |
| Passage recall at 5 | 13 / 17 | 13 / 17 |

The v1 search matched “10 days” inside “110 days” and “0 days” inside both quantities. The v2 search checks adjacent digits, common decimal separators, signs and exponent markers. Use `numeric_boundaries=False` to reproduce v1. The check cannot convert units, interpret every number format or determine applicability.

Both versions missed q05 through q08, the four paraphrases. For example, “retain the signed form” did not retrieve “keep the signed form”. The remaining development queries check exact phrases, cross-page evidence, negation, exceptions, units, applicability and excluded text. The v2 change used the observed errors. Results on these same inputs are a regression check. Use independent, permitted examples before making broader quality claims.

## Reproduce

Run the [full service checks](../documentation/FOUNDATION_CHECKS.md) with the locked PDF environment. With the disposable PostgreSQL and MinIO test environment already configured, run the following command.

```sh
python -m pytest -q tests/test_retrieval_baseline.py
```

The test compares the raw run with the saved JSON, checks both result sets and verifies refusal after withdrawal. No model calls, weights, credentials or third-party publication contents are included.
