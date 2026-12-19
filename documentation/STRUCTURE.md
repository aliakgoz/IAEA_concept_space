# Locate structured evidence

Apply migrations 0001 through 0020 in order with the [local service setup](FOUNDATION_CHECKS.md). Back up PostgreSQL, original objects and service roles first. These checks use self-authored documents. No IAEA edition was imported. Neither decoder uses OCR, an AI model, a browser or a remote document service.

## Search a PDF table

Import an [approved digital PDF](PDF_IMPORT.md) and grant access to the specific revision. Open the original alongside the returned evidence. Use the READER account with a read-only object store.

```python
from infrastructure.pdf_import import read_order
from infrastructure.pdf_search import search_pdf

source, order = read_order(reader_db, reader_store, revision_id, profile="reading-order/2")
hits = search_pdf(reader_db, reader_store, revision_id, "110 days", kinds=("cell",))
for hit in hits.passages:
    print([s.fragment.text for s in hit.sections])
    print(hit.caption.fragment.text, hit.column_header.fragment.text, hit.row_label.fragment.text)
    print(hit.cell.row, hit.cell.column, hit.lines[0].page, hit.lines[0].box)
    print([n.fragment.text for n in hit.notes])
```

The default search uses profile 2 for paragraphs and list items. Pass a tuple in `kinds` to select other regions. The engine matches one block at a time. A repeated column heading, margin or note cannot extend a cell match. A note that qualifies a hit appears in `notes`. A footnote hit has a `target` line. Inspect both before using the result. A superseded revision requires an explicit [historical search](PDF_REVISIONS.md#retrieve-historical-evidence).

| Region | Evidence and interpretation |
|---|---|
| heading | A visually distinct numbered heading points to its explicit parent. A passage lists ancestor headings in root-first order. An absent parent sends uncertain headings and prose to review. |
| table, column, cell | A numbered English caption precedes at least two aligned rows with two to sixteen columns. Each cell needs a separate native line. The first row has distinct labels. Data rows are numbered continuously from one. Each segment has header row zero. |
| continuation | A separate block links to the first caption. The next physical page must start with the same table number and an explicit continuation label. The column labels, number and alignment must agree. Search the table title or a cell to retrieve the initial caption. |
| footnote | A short line in smaller type near the bottom of the page has one matching bracketed marker in the preceding text on that page. Ambiguous links require review. |
| figure | A numbered English caption matches one nearby bitmap above it. The caption and bitmap have separate page boxes. The worker reads resource positions without materializing image bytes. |
| equation | A single native line with one equality sign and a printed number in parentheses. The engine does not interpret the expression. |
| reference | A numbered entry in square brackets below a References or Bibliography heading. This identifies the printed entry only. |

Profile 1 remains available through `read_order` and `search_pdf(..., profile="reading-order/1")`. For compatibility, `read_order` defaults to profile 1. Migration 0016 allows the importer to commit both profiles with one layout and outbox event. Each contains only derived references, labels and coordinates. The reader reconstructs the selected profile and checks the saved record. An older revision without the selected profile supports read-only reconstruction. A single-file retry stores missing profiles. It does not parse the PDF again. Missing bitmap positions in older layouts require review.

[Revision comparison](PDF_REVISIONS.md) uses `paragraph-diff/2`. A cell key contains the table number, first-column text and column position. Duplicate keys need review. The containing headings, caption, row label, column label and linked notes contribute context. The rules never turn a table value into an automatic obligation. A new original can change a picture without changing its caption. Review that figure until pixel equivalence is known. Existing reports retain their initial profile.

## Import an HTML, XML or DOCX original

The operator supplies a trusted `SourceDocument` and `SourceRevision` with the exact SHA-256, size, media type, edition, collection permission and recorded basis. Keep AI processing and redistribution decisions separate. The operator uses an administrative connection for permission and grant changes only. Keep source and reader credentials separate.

```python
from infrastructure.markup_import import approve_markup, import_markup, read_markup
from infrastructure.postgresql.source_repository import SourceRepository

key = approve_markup(admin, document=document, revision=revision, principal_id=importer_id)
admin.commit()
import_markup(source_db, writer_store, key, lambda: approved_path.open("rb"))
SourceRepository(admin).grant_original_read(revision_id=key, principal_id=reader_id)
admin.commit()
doc = read_markup(reader_db, reader_store, key)
for anchor in doc.anchors:
    print(anchor.statement.id, anchor.part, anchor.element.path, anchor.ancestors)
    print(anchor.fragment.start, anchor.fragment.end, doc.resolve(anchor.fragment))
```

Resolve a saved statement with `doc.locate(statement_id)`. Each element has a one-based path of sibling positions from the document root. The DOCX path starts in `word/document.xml`. Original bytes remain in the object store. The decoded layer joins captured blocks with one line feed. Half-open Unicode offsets apply to this layer. XML entity expansion of predefined characters, inline text runs and line breaks follow the decoder. Do not apply these offsets to a ZIP entry or raw file bytes. Sections span their descendants in the decoded layer. The layout records the engine version and a count of selected omissions. The reader checks the original digest, parses the original again and compares the derived layout. Inspect any discrepancy before changing the profile.

| Media type | Supported input |
|---|---|
| `text/html` | Balanced UTF-8 HTML with explicit headings, paragraphs, items, cells and captions. Script, style, template, head and marked hidden subtrees are excluded. CSS visibility and browser layout are outside this profile. |
| `application/xml` | UTF-8 document trees with title, heading, section, paragraph, list, table, footnote and reference elements recognized by the [decoder](../infrastructure/markup_worker.py). DTDs and processing instructions are refused. |
| `application/vnd.openxmlformats-officedocument.wordprocessingml.document` | DOCX main body, Heading1 through Heading9 styles, text runs, tabs, breaks and table paragraphs. Tracked changes, fields and macro packages are unsupported. The engine does not resolve relationships or inspect drawings. |

The isolated decoder has no network or filesystem access after startup. It reads at most 4 MiB, limits output to 8 MiB, accepts at most 4096 text blocks and stops after eight seconds of wall time. It refuses nested text blocks and unsupported structures. DOCX bounds include 256 ZIP members, 16 MiB of declared uncompressed data and a 4 MiB main part. The engine opens selected parts in memory. An omitted-subtree count is a diagnostic, not an estimate of completeness.

Migration 0017 protects the layout, canonical records and original read path for these three media types. Reconcile any previous records for these types before migration. A reader needs an active permission and its own grant. Use `withdraw_markup(admin, key)` and commit to close future reads and imports. Existing local copies require separate controls. On rollback stop import and read services, preserve all evidence and withdrawal records, and reconcile grants on a separate database before restoring service.

## Development checks on 2026-12-18

- The [three-page fixture](../evaluation/structure_reference.py) has 34 native lines. Both drawing orders matched all 34 expected source positions. Profile 1 flagged 24 lines. Profile 2 matched the expected hierarchy, 12 values, six heading cells, a note, a figure position, an equation and a reference. Malformed rows, unknown parent levels and mismatched continuations have separate rejection cases.
- A changed value on page 2 went from 110 to 120 days. Only that data cell changed. The illustration needed a separate check. Historical search retained the earlier cell and its caption. See [search and revision tests](../tests/test_pdf_revisions.py).
- The [three non-PDF samples](../evaluation/element_reference.py) have the same four English blocks with a Unicode dash. All twelve matched the expected text, element paths and code-point offsets. The [integration checks](../tests/test_markup.py) compare original bytes, grants, concurrent retries, rollback, withdrawal, invalid input and a modified layout. Plain text retains its [original UTF-8 path](SOURCE_ARCHIVE.md).
- These are development cases. Merged or multiline cells, vector drawings, complex mathematics, non-English label conventions, additional document vocabularies and independent evaluation across publishers still require work. Keep unsupported files and uncertain regions for authorized review.
