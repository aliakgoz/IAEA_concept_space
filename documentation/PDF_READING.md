# Check PDF reading order and find a passage

Use [the approved native PDF importer](PDF_IMPORT.md) first. A digital PDF with a usable text layer needs no OCR. This profile makes no OCR or model requests. A page with no body text is a review item. An illustration, a blank sheet, a raster scan and a damaged text layer can all produce that signal.

## Read a revision

Install the two Python environments and apply migrations 0001 through 0020. Use a READER login, a read-only object store and the revision UUID from the operator. The same principal and file checks apply to the native PDF, its reading order and phrase search.

```python
from infrastructure.pdf_import import read_order
from infrastructure.pdf_search import search_pdf

source, order = read_order(reader_db, reader_store, revision_id)
print(order.pages_without_body, order.review_count)

result = search_pdf(reader_db, reader_store, revision_id, "keep the original signature")
for passage in result.passages:
    print(passage.number, passage.block_id)
    for line in passage.matched_lines:
        print(line.page, line.line, line.box, line.fragment.text)
```

The example phrase comes from the [test sheet](../evaluation/layout_reference.py). Use the optional number filter for a printed numeric paragraph label, such as `number="1.4"`. This profile supports one exact revision. It folds case and collapses whitespace for comparison. It returns the original matched lines and the other lines in their paragraph. Inspect the surrounding text, including conditions and negation. The default search rejects partial numeric matches at common digit, decimal, sign and exponent boundaries. Set `numeric_boundaries=False` to reproduce the raw substring check. This does not establish the meaning of a quantity. See the [24-query evaluation](../evaluation/RETRIEVAL.md).

Check `result.history.state` before using a passage. Superseded revisions yield no ordinary matches. Use `include_superseded=True` for a deliberate [historical search](PDF_REVISIONS.md#retrieve-historical-evidence). A file with no recorded history has state `unlinked`. The search cannot determine legal authority or regulatory effect.

By default, search uses [profile 2](STRUCTURE.md) and returns at most one occurrence per paragraph or list item. Use the explicit profile option to reproduce the original grouping. The default limit is 20 results, with an upper bound of 100. A phrase has at most 256 characters. Check `more`, `excluded_blocks` and `pages_without_body` before interpreting an empty result. Headings and other named regions require explicit selection. Margins and unresolved regions are excluded. A separate [catalogue query](IAEA_CATALOGUE.md) searches publication metadata.

## Evidence model

- `native-lines/1` retains the original statement and fragment IDs, code-point offsets, boxes and parser order. Physical line numbers use that original order, which may differ from the visual sequence.
- `reading-order/2` adds [nested heading paths, cells and other named regions](STRUCTURE.md).
- `reading-order/1` stores ordered statement IDs, block type, heading reference, number, review reason, repeating margins and pages without body text. It never rewrites the original or copies paragraph text into the derived table. A block ID includes the profile, type and ordered statement IDs. Changing the grouping changes the block ID.
- The algorithm detects repeated headers and footers within the outer 8 percent of a page. A larger text line can mark a heading. A clear gutter separates two left-to-right columns. Within a column, nearby lines with aligned starts and a lower-case continuation can join. A cross-page continuation requires adjacent pages, matching page edges and an unfinished preceding line. There is no join across a page with missing body text.
- The profile separates recognized list markers. It flags ambiguous numbers, replacement characters, incomplete continuations, split words and likely cell grids. It does not infer a missing word. The thresholds are development heuristics. They need separate evaluation on publisher layouts, mixed writing systems, nested headings and unusual tables. Some tables can resemble flowing text.

## Persistence and recovery

Back up the existing database and private objects. Migration 0013 adds a table and two restricted functions. Existing SOURCE and READER logins get their respective function grants. The catalogue login gets neither. The reading record commits with the revision and outbox event. A conflicting order fails. The service checks the saved order against the frozen layout on retrieval. This avoids another PDF parse. A read still verifies the original and rebuilds the expected grouping in memory. It is not an indexed corpus query.

A revision imported before migration 0013 remains readable. Its reader derives the grouping in memory without inserting anything. A subsequent authorized repeat import can persist that grouping without a new source event. Revocation blocks a new lookup. Preserve the old profile and add a new version when changing layout rules. To roll back, disable the derived operations and retain the table and native evidence. Check withdrawals before enabling any restored copy.

## Development check

The five-page synthetic document has a known visual sequence, deliberately interleaved drawing commands, two columns, two page fragments of one paragraph, list items, a raster-only page and a three-column grid. The expected coordinates and sequence are separate from the parser. The second pass reverses the drawing order. Run the following with [disposable services](FOUNDATION_CHECKS.md).

```sh
python -m pytest -q tests/test_pdf_import.py tests/test_pdf_reading.py
python -m scripts.check_plan
```

| Check on the reference document | Observed result |
|---|---|
| Native line location | All 36 original lines matched the expected page, left edge and enclosed baseline. |
| Body order and grouping | 28 body lines formed 23 blocks in the expected sequence on both runs. |
| Eligible content | Seven paragraphs and two list items. Three headings provide context. |
| Margins | Four headers and four footers stayed available as separate evidence. |
| Review | Eleven blocks were left for review. Page 3 had no native text. No OCR ran. |
| Cross-page phrase | Paragraph 1.4 returned page 1 line 11 and page 2 line 2 under the first heading. |
| Negative case | No match joined page 2 with page 4 across the raster sheet. |

These are deterministic regression checks on a self-authored sheet. They provide no estimate of performance on actual IAEA publications. Independent review and an evaluation set separate from these development examples are still required.
