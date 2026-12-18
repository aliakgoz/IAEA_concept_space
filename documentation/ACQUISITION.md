# Discover publications and prepare permitted inputs

## What the inventory measures

NROKS is an independent research initiative. It is not an official product or interpretation of any source organization.

Two complete metadata reads on 2026-12-18 returned 1,506 unique DOI records for [Crossref prefix 10.61092](https://api.crossref.org/prefixes/10.61092/works?rows=0). Each read had seven pages and produced the same [normalized fingerprint](../data/iaea/crossref-2026-12-18/manifest.json). The [source rows](../data/iaea/crossref-2026-12-18/records.jsonl) contain bibliographic facts. They exclude abstracts, contributor lists, publication contents and model outputs. See [Crossref metadata access](https://www.crossref.org/documentation/retrieve-metadata/rest-api/) and [cursor pagination](https://www.crossref.org/documentation/retrieve-metadata/rest-api/tips-for-using-the-crossref-rest-api/).

| Measure | Count |
|---|---:|
| DOI metadata records | 1,506 |
| Reports / edited books / proceedings articles / books / monographs | 1,156 / 334 / 9 / 5 / 2 |
| DOI records with a valid ISBN | 272 |
| Reviewed pilot citations | 18 |
| Same normalized ISBN, title and year | 6 |
| Combined entries | 1,518 |
| Combined entries flagged for review | 44 |
| Combined entries with a verified English pilot edition | 18 |
| Combined entries with unresolved language | 1,500 |
| IAEA originals imported / IAEA claims extracted | 0 / 0 |

The six linked editions are SF-1, GSR Part 2, GSR Part 3, GSR Part 7, NSS No. 13 and NSS No. 20. The DOI inventory covers only part of the publications. Twelve reviewed citations had no qualifying match. Retain all other records separately. A DOI can represent one contribution to a volume. Neither a prefix nor an ISBN establishes publication ownership, language, validity or permission.

Review indicators overlap. Fourteen entries share publication codes, twelve share a title and year, ten report a different publisher, nine are proceedings components and one has a date that needs investigation. The year for INDC(NDS)-253 is recorded as 1901 although its title identifies a 1991 meeting. Keep the supplied year until a publication record confirms the correct date. Never infer language from a title or publisher name. Reconcile the snapshot with [IAEA collections](https://nucleus-apps.iaea.org/nss-oui/collections/publishedcollections) and other publication registers under TASK-002-K.

## Read and refresh

Use the locked foundation environment. These commands search the merged public files offline. The title query includes GSG-3, SSG-23 and IAEA-TECDOC-1814.

```sh
python -m infrastructure.discovery --summary
python -m infrastructure.discovery --find "safety case"
```

Apply migrations 0001 through 0018 after a backup. With the CATALOGUE login in ESKU_CATALOGUE_DSN, use the following commands to register and query the separate DOI snapshot. The SOURCE and READER grants are independent.

```sh
python -m infrastructure.discovery --register
python -m infrastructure.discovery --find-doi "9789201045164"
```

Registration of the local catalogue copy inserted 1,506 records and then zero on replay. The database retained the existing 18 reviewed ISBN records, with zero approved files, full texts and knowledge atoms. A separate integration test restored and verified the discovery set and detected an altered field.

Only an operator should enable a public metadata refresh. Select a new output directory. The previous snapshot remains available if a page is incomplete or the count changes. The command contacts the fixed Crossref registry only. It does not visit a publisher link. Add `--use-system-network` only for a trusted HTTPS proxy and system trust roots. Review differences before registering anything. A missing DOI does not withdraw an archived document.

```sh
python -m scripts.refresh_discovery --allow-crossref-metadata --previous data/iaea/crossref-2026-12-18 --output local-data/discovery-next
python -m infrastructure.discovery --directory local-data/discovery-next --compare-with data/iaea/crossref-2026-12-18
```

## Check an exact file

Follow the [file approval procedure](PDF_IMPORT.md#register-import-and-read). The trusted operator selects a reviewed source, issuing organization, edition key, language, permission basis, SHA-256 and byte count. The source login has no authority to issue itself a permit. File acquisition, model processing, external processing location and redistribution require distinct checks.

```python
from infrastructure.pdf_intake import Target, Publisher, upload, poll_directory, poll_publication

target = Target(citation_id, revision_id)
status = upload(source_db, writer_store, target, blocking_binary_stream)
outcomes = poll_directory(source_db, writer_store, private_directory, [target])
publisher = Publisher(approved_exact_url, approved_fixed_ipv4)
remote_status = poll_publication(source_db, writer_store, target, publisher)
```

Select the applicable route. Upload ignores client filenames. The caller owns the authenticated blocking stream and transport limits. Directory intake uses a trusted private Linux directory. Publish each complete file by atomic rename to its revision UUID and the suffix .pdf. Unlisted names have no authority. Links, special files and concurrent changes are rejected. A sweep handles up to 500 targets. Run another sweep to detect arrivals or resume. Use [import_batch](PDF_BATCH.md) for efficient replay without opening committed objects.

The HTTPS monitor requires separate operator authorization for the exact URL. It uses a pinned public IPv4 address, port 443, certificate and hostname validation, no redirects, no proxy and no cookies. It reads at most the approved byte count plus one. A probe reads even an unchanged resource to compare bytes. Limit the frequency and duration of each run. A missing source, a changed fingerprint or a network failure never replaces or deletes the stored revision. Investigate changes, check new rights and record a [reviewed replacement](PDF_REVISIONS.md). A directory or URL check verifies the observed input. Verify the stored object through a separate reader or verification job.

These are internal, operator-triggered interfaces. No network listener, scheduled collection or hosted upload service was enabled. The remote PDF integration used a disposable TLS origin and a self-authored PDF. Only the public metadata API was polled externally. Production scheduling, stronger transport limits and egress isolation remain open.

## Measure before dispatch

```python
from infrastructure.workload import TokenLengths, prepare
report = prepare(reader_db, reader_store, approved_revision_ids, TokenLengths(model_root))
```

Use the [pinned CPU dependencies and tokenizer](SEMANTIC.md). The input plan rechecks authenticated reader access, file collection and model use permissions, current revision, original bytes, layout and evidence. Store this report privately. The report fingerprints the revision, file, reading profile, token counts and tokenizer. Each inaccessible revision returns only its requested ID and a withheld status. Review missing text, ambiguous numbering and out-of-range inputs. A measured paragraph count does not establish coverage of omitted tables, figures, headings or other regions. A report cannot authorize later dispatch.

With the [disposable test services](FOUNDATION_CHECKS.md) and an unused output path, run the explicit tokenizer probe.

```sh
python -m scripts.measure_semantic --device cpu --models /absolute/path/to/model-cache --tokenizer-only --output /tmp/workload.json
```

The [saved preflight](../evaluation/workload_v1.json) covers 18 numbered paragraphs on three synthetic pages and 248 input tokens. The three headings were excluded. No embedding, OCR or external model call was required. Original access and authorization are checked again before consumption. No measured throughput for IAEA text or GPU capacity is available.
