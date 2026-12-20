# Reopen an unresolved English review

## Source coverage on 20 December 2026

The [English edition register](../data/iaea/hierarchy-2026-12-18/english-files.jsonl) retains its first 28 slots. It covers 30 files in two independent IAEA sequences. The 185 publication records include 33 verified print ISBNs. Check the title page and physical page 6 for each new entry.

| Slot | Series level | Edition | Year | Print ISBN | PDF pages | Physical pages held |
|---:|---|---|---:|---|---:|---|
| 29 | Safety Guide | GSG-6 | 2017 | 9789201028174 | 68 | 8, 46, 52, 56, 62, 65, 66 |
| 30 | Implementing Guide | NSS No. 9-G (Rev. 1) | 2020 | 9789201051196 | 116 | 80, 84, 114 |

These ten pages contain six blank pages, two pages with crop marks and two with print identifiers. The [page screen](../infrastructure/iaea_page_review.py) preserves the ten holds. Follow the published order next at GSG-7 and NSS No. 10-G (Rev. 1). Keep the two series distinct.

## Definition diagrams

Use the separate [source boxes](../data/iaea/hierarchy-2026-12-18/definition-regions.jsonl) for SSR-2/1 (Rev. 1) physical page 89 and SSR-3 physical page 143. For a technical cross-check, compare embedded TrueType glyph bytes and metrics against uniquely mapped characters in the same PDF. Keep the original extracted symbols. Verify reconstructed labels against each visible source. A missing or ambiguous shape must remain unresolved.

The independent geometry check used grayscale renders at 288 dpi. Between the heading and the foot of the figure, group contiguous dark columns with a vertical run of at least 60 PDF points. Record each divider's centre, start and end in PDF points. Pass these six ordered triples to `Diagram.compare_layout`. It reconstructs each label's nearest enclosing band and rejects inconsistent nesting. [The tests](../tests/test_iaea_page_review.py) replay the observed geometry without requiring the originals. The two headings describe different scopes. Both pages stay on hold for independent expert review. Do not infer concept equivalence from shared labels.

## Resume a review

Apply [migration 0021](../infrastructure/postgresql/migrations/0021_review_checkpoint.sql) after 0020. Provision the reader with the scoped grants in [services.py](../infrastructure/postgresql/services.py). The application uses the [review checkpoint](../infrastructure/review_checkpoint.py) for unresolved cases only.

1. Pass a reviewed English request and one to five ordered paragraph numbers to `remember`. The reader must have current access to the exact edition and the source must explicitly permit model processing.
2. If a previous assessment is relevant, supply its fingerprint as `observation`. Verify its version, source and policy independently. Keep the ticket, original query and assessment in the caller's protected task context. The database stores a fingerprint and source references. It contains no duplicate question, source text, model scores or decision in this table.
3. Call `resume` with the ticket, original query and the same observation fingerprint. The service obtains paragraph order from the database and checks the evidence against the live source. It checks permissions again before returning items. Missing permission, a changed question, mismatched evidence or an altered observation prevents reuse.
4. Treat the returned items as pending. An observation digest binds historical evidence to the review. It cannot authenticate a model run, answer a question, approve a link or grant access. A fingerprint can reveal information through guessing. Protect the checkpoint store.

The [recovery tests](../tests/test_review_checkpoint.py) reproduce 10 held transfer pairs and three earlier regressions using a separate rendering of the original synthetic statements. They check 60 ranked passages for 12 unsupported questions after database restoration. A second reader with access to the same document cannot open another reader's review. The tests also exercise grant withdrawal, altered candidate order, retry and source withdrawal. Original benchmark scores remain unchanged.

This covers evidence replay. A durable task controller must still supply private inputs. Test direct answer evidence on fresh examples and compare the remaining model tiers before deployment.
