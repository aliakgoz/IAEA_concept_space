# Import an authorized PDF and locate its evidence

An operator approves one file, one catalogue edition and one importer. The importer stores the original bytes and the native text layer. A reader needs a separate revision grant. The [18 IAEA catalogue entries](IAEA_CATALOGUE.md) have no such file permissions. The PDF integration tests use self-authored documents. See [batch import](PDF_BATCH.md) for priority, readiness checks and recovery after interruption.

## Install the reader

Use CPython 3.12 on Linux x86-64 with `libseccomp.so.2` and procfs. Use the application environment from the [README](../README.md). Install the PDF reader outside the checkout. The two environments use different versions of Pydantic.

```sh
python3.12 -m venv ../nroks-pdf-env
export ESKU_PDF_PYTHON="$(cd ../nroks-pdf-env && pwd)/bin/python"
"$ESKU_PDF_PYTHON" -m pip install --only-binary=:all: --require-hashes -r requirements-pdf.lock
"$ESKU_PDF_PYTHON" -m pip check
```

The [worker](../infrastructure/pdf_worker.py) uses [docling-parse 7.29.1](https://pypi.org/project/docling-parse/7.29.1/) and [docling-core 2.110.0](https://pypi.org/project/docling-core/2.110.0/). Both distributions declare MIT licenses. Keep the dependency notices and review third-party components before redistribution. This profile uses the native parser without model weights or OCR. The [CI runner](../scripts/run_ci.sh) installs both locked environments.

## Register, import and read

1. Back up the database and original objects. Apply migrations 0001 through 0020. Configure separate [service accounts](FOUNDATION_CHECKS.md#database-access) and a private [original store](SOURCE_ARCHIVE.md). Register a reviewed citation through the catalogue role.
2. Obtain a documented basis that covers acquisition, storage and local native text extraction. Verify the edition and obtain the SHA-256 and byte count from a trusted manifest before the importer opens the file. Keep AI processing and redistribution separate. The software cannot establish rights or verify the operator's decision.
3. In a trusted setup session, use `approve_pdf` with the stored citation UUID, the SOURCE principal UUID, a stable document key and the verified manifest. Keep administrator credentials out of the importer. The citation preserves the publication year and ISBN. Do not invent a publication day or regulatory status.

```python
from core.knowledge_model.source import OriginalContent, Permission, SourceDocument, SourceRights
from infrastructure.pdf_import import approve_pdf

revision = approve_pdf(
    admin, citation_id=citation.id, principal_id=source_principal,
    document=SourceDocument(key=document_key), edition_key=edition_key,
    original=OriginalContent(sha256=manifest_sha256, byte_count=manifest_size),
    rights=SourceRights(collection=Permission.ALLOWED, basis=review_reference),
)
```

4. Give the SOURCE service the returned revision UUID. Supply a trusted local path and a bounded blocking file opener. Never take a file path, identity or URL from the publication. The adapter makes no network request to the publisher.

```python
from infrastructure.pdf_import import import_pdf

source = import_pdf(source_db, writer_store, revision_id, lambda: local_path.open("rb"))
print(source.layout.quality)
```

5. Grant read access separately with `SourceRepository(admin).grant_original_read(revision_id=revision_id, principal_id=reader_principal)`. Use a READER connection and a read-only store. The example takes a previously saved statement UUID from an evidence link.

```python
from infrastructure.pdf_import import read_pdf

source = read_pdf(reader_db, reader_store, revision_id)
hit = source.locate(statement_id)
print(hit.page, hit.line, hit.paragraph, hit.box)
print(source.resolve(hit.fragment))
```

Use `revoke_original_read` for one reader or `withdraw_pdf(admin, revision_id)` for the file. Withdrawal denies subsequent adapter imports and reader or verification lookups. An exact retry cannot reinstate withdrawn permission. Revocation does not recall earlier reads. Source service logins have trusted access to canonical fragments. Keep them and the object stores private. Production controls for derived data remain open.

## Interpret a location

| Field | Meaning in native-lines/1 |
|---|---|
| Revision | Exact document, edition key and original SHA-256. A new file requires a new authorization. |
| Page and line | Physical page and native nonblank text line, both counted from one. The parser supplies the order. The parent section spans the page text. |
| Box | Left, bottom, right and top in PDF points for the complete line, including a printed number. The origin is the bottom left of the displayed crop. The parser normalizes page rotation. |
| Paragraph | A numeric label such as `2.3.` at the start of this line. The stored value is `2.3`. Unnumbered lines have no inferred label. Review lists and ambiguous prefixes. |
| Text span | Zero-based Unicode offsets in the frozen decoded text. The end is exclusive. One LF separates lines and one form feed separates pages. Empty pages retain their positions. The evidence fragment omits an identified number and its spacing. The full page preserves them. |
| Quality | Line count, page numbers with no native text and count of replacement characters. These measurements cannot certify reading order, visibility or transcription accuracy. |

In the two-page test document, the second statement on page 2 carries paragraph 2.3. Its printed baseline is at 710 points. The test retrieves the statement through the evidence ID of a stored rule-derived proposal, checks the text and box, and preserves the negative recommendation. The original byte stream remains available for visual review.

## Failure, recovery and revision checks

The importer locks the permission for the transaction, verifies the fingerprint and checks a PDF header, trailer and cross-reference pointer. It rejects encryption markers except for [individually reviewed originals](PERSONAL_REFERENCE.md) with copying enabled and no opening password. These checks are a limited preflight. Do not rely on them to validate every PDF structure. The child runs with a clean environment. It loads trusted font resources before receiving input and checks that the system call filter blocks socket creation and new file opens. Use a disposable isolated host for untrusted input. This process filter alone does not provide production containment.

Default limits are 32 MiB of input, 512 pages, 30,000 native lines, 12 MiB of output, 768 MiB of virtual memory, 25 CPU seconds and a 35 second process timeout. A reviewed copy over 400 pages can use at most 40,000 lines. A lower caller limit still applies. The timeout covers parsing only. The caller must bound local file access and database and object-store operations. All-empty text, invalid geometry and unsupported outputs fail before the object write. Review any page without native text.

The object store uses conditional writes. PostgreSQL commits the revision, layout, sections, fragments, statements and a single event together. A failed transaction may leave one private object. Retry the approved import with the same bytes. Never delete a shared object without a reference check. A duplicate verifies both the supplied bytes and the archived object and reuses the saved layout. Back up permits, layouts, grants, service identities, logins and original objects together. Before rollback, disable ingestion and restore to a separate database. Reconcile new records and withdrawals before opening access.

Use `compare_lines(before, after)` from `core.knowledge_model.pdf` for two revisions of one document. It pairs unique printed numbers first and otherwise uses exact text in occurrence order. The output distinguishes additions, removals, changed text, moved lines and unchanged lines. It does not infer semantic equivalence or schedule processing. Preserve this profile for old evidence when introducing new parsers. A separate [reading profile](PDF_READING.md) links native evidence into multi-line paragraphs with heading context. Review complex layouts independently. Tables, graphics and conditional OCR remain open.

## Reproduce

With the [disposable services](FOUNDATION_CHECKS.md) configured, run `python -m pytest -q tests/test_pdf_import.py`. See [reading order and paragraph search](PDF_READING.md) for the additional layout tests. The complete foundation check fails on skipped tests. It uses synthetic content only and makes no AI requests.
