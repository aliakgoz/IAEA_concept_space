# Prioritize and import approved digital PDFs

NROKS is an independent research initiative. It is not an official product or interpretation of any source organization.

## Check current series

Apply migrations through 0020 and [register the two IAEA series](IAEA_HIERARCHY.md). With the SOURCE login run `python -m infrastructure.pdf_batch --hierarchy`. This checks the 29 verified ISBN records in series order. The complete register remains searchable without any file grant.

## Check the pilot

Apply migrations 0001 through 0020. Register the [reviewed citations](IAEA_CATALOGUE.md#search-and-registration) with the CATALOGUE login. Switch to the designated [SOURCE login](FOUNDATION_CHECKS.md#database-access) and set `ESKU_SOURCE_DSN` in private configuration.

```sh
python -m infrastructure.pdf_batch --pilot
```

The command checks all fields of the 18 reviewed editions against PostgreSQL. It stops if a citation is missing or differs. It does not visit a publication link, open a PDF, assign a permission or submit a model job. Keep this report private. A CATALOGUE or READER login cannot run the readiness query.

The report lists each ISBN once. A citation can have several approved file revisions. Each file shows the exact revision UUID, whether the import committed and three separate decisions for collection, AI processing and redistribution.

| Edition state | Meaning for this SOURCE login |
|---|---|
| `no_active_permit` | No visible active file. An absent, withdrawn or other importer's permission produces the same empty list. This says nothing about the publisher's terms. |
| `ready` | At least one approved file has no committed layout. Check local availability and the exact revision before import. |
| `imported` | All visible approved revisions have a committed layout. Retrieval still needs a separate reader grant and original verification. |

The counts describe the current login. To count the historical corpus, inspect the canonical records separately. Withdrawal can hide an archived revision from this report.

## Set the order

The [NROKS policy](../data/nroks/source_priority.json) follows [project scope](../PROJECT_SCOPE.md). IAEA comes first. The next tiers include OECD-NEA, EU, Euratom and NRC, then ICRP, UNSCEAR, WENRA and ENSREG. Unlisted publishers follow. Change the ordered JSON lists or use `--policy` with a trusted local policy file. Each inner list contains the names of publishers at one priority. Names match in full after case and whitespace normalization. Duplicate names fail validation.

Within one publisher tier, exact reviewed IAEA editions follow the current series register. Other editions follow in publication code and ISBN order. Files within the same citation keep their input order. The policy uses registered metadata. It cannot grant access, establish authority or determine whether a requirement applies. The ESKU core has no issuer list.

## Run a batch and resume

Use the [native PDF setup and file approval procedure](PDF_IMPORT.md#register-import-and-read) for each candidate. The trusted operator supplies a manifest of citation UUIDs, revision UUIDs and local paths. Keep it outside the repository. Do not open files to construct the batch. Paths must come from trusted configuration.

```python
from infrastructure.pdf_batch import BatchItem, import_batch

items = tuple(
    BatchItem(citation_id, revision_id, lambda p=path: p.open("rb"))
    for citation_id, revision_id, path in manifest
)
results = import_batch(source_db, writer_store, items)
for result in results:
    print(result.position, result.status)
```

Supply 1 to 500 entries. The importer validates the complete manifest structure before the first file operation. Results follow processing order. The zero-based position identifies the original entry. Each unique citation and revision pair has at most one attempt per run. The importer rechecks the locked permission, the exact citation and the size limit before opening a candidate. Withdrawal after the initial query can still stop an import.

| Result | Operator action |
|---|---|
| `imported` | The transaction committed. Check the source before using derived evidence. |
| `already_imported` | The existing layout matched the approved pair. No local file or stored original was opened. Use a reader to check the archive. |
| `duplicate` | The same pair appeared earlier in this run. Check the first result. |
| `withheld` | Check the assignment, citation and active permission. |
| `invalid` | Check the fingerprint, file, limits and stored metadata. A corrected file needs its own matching authorization. |
| `unavailable` | Check the local stream or object store before retrying. |
| `database_error` | Inspect the failed transaction before retrying. |

Each file has its own transaction. The revision, evidence, layout, reading order and event commit together. An original object can survive a failed database write. The conditional store verifies and reuses it on retry. Do not delete an object that another revision may reference.

On interruption or connection loss, submit the manifest again. The committed layout identifies completed work under the same file lock. A second operator can safely retry the same approved pairs with the same importer identity. A new grant needs a new readiness check. This path requires explicit resubmission. Automatic directory monitoring and upload are separate work.

## Verification on 2026-12-17

An isolated copy of the earlier pilot database upgraded from migration 0011 to 0014. The private command matched 18 IAEA editions at priority 1. All 18 had no active permit. The database contained zero file permissions, imported revisions, claims and registration events. The [integration tests](../tests/test_pdf_batch.py) also passed 18 unapproved entries to the importer with an opener that fails if called. No opener ran.

| Test with self-authored files | Observed result |
|---|---|
| Seven entries in one batch | Two imported, one duplicate, one withheld, one missing file, one damaged PDF and one wrong fingerprint. A targeted retry of the missing and mismatched inputs raised the imported count to four. |
| Failure on the second of three registration events | The first and third transactions committed. The second left no source rows. After retry, three revisions had three events and three object versions in total. |
| Interruption on a second revision, then two concurrent restarts | The first revision stayed committed. Only one restart opened the second file. Two registration events remained. |
| Withdrawal between readiness and file access | The importer withheld the file without opening it. |

The PDF tests use native text. No IAEA publication text, OCR or model service was used. See [the evaluation plan](../evaluation/EVALUATION_PLAN.md) for the remaining work.
