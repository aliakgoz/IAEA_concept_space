# Guide intake and page checks on 2026-12-18

## Scope and order

Use the [official IAEA hierarchy](IAEA_HIERARCHY.md) to select the next edition. Check the subject headings, revision and replacement notes in the [IAEA status report](https://nucleus.iaea.org/sites/committees/Policy%20Documents/status.pdf). Use [the IAEA portal](https://nucleus-apps.iaea.org/nss-oui/collections/publishedcollections) for order within a level. Preserve the two series separately. The new register digest covers the same 185 records with five more verified print ISBNs. The previous digest remains in the earlier Git revision and the local database. A repeat write to the current register inserted no rows and no citations.

The [file manifest](../data/iaea/hierarchy-2026-12-18/english-files.jsonl) gives the exact source URLs. Later slots preserve existing archive numbers. The importer uses series order even when a file arrived later. GS-G-3.1 is superseded by GSG-20 and is absent from this wave.

| Archive slot | Guide | Physical PDF pages |
|---:|---|---:|
| 20 | GS-G-2.1 | 159 |
| 21 | GS-G-3.5 | 157 |
| 22 | GSG-1 | 68 |
| 23 | GSG-2 | 120 |
| 24 | GSG-3 | 176 |
| 25 | NSS No. 2-G (Rev. 1) | 80 |
| 26 | NSS No. 7 | 48 |

Check the publication code, year, title, ISBN, exact bytes and file permissions separately. All seven guides allowed private native copying. Together with the [initial check](PERSONAL_REFERENCE.md), 26 English files have 2,754 physical pages. Three are view-only. There were 23 private imports, 2,506 pages, 108,486 line statements, 85,146 reading blocks, 23 registration events and no knowledge atoms or model plans. No OCR, rented GPU or external model was used. These layout counts cannot serve as paragraph totals.

## What the page screen checks

Run the checks in the locked application environment.

```sh
python -m infrastructure.iaea_files --directory /private/numbered
python -m infrastructure.iaea_page_review
```

The first command checks original bytes. The second checks the pinned [page metadata](../data/iaea/hierarchy-2026-12-18/reviewed-pages.jsonl) offline. It does not re-render pages. The three-reader comparison produced 269,245 term-page pairs on 2,399 pages. It flagged 96 pages in the first group and 32 in the guide group. Of all 128 flags, 107 pages lacked common terms and 15 had replacement characters in the primary layer. These symptoms overlap.

The review used 144 dpi grayscale images and an inspection of the page layouts. Each flagged page has exactly one layout category. Page numbers start at one and include the cover.

| Category | Pages | Observation |
|---|---:|---|
| White | 60 | All pixels were 255 in this render. |
| Trace | 29 | At most 21 nonwhite pixels and no pixel darker than 210. |
| Print mark | 10 | Only a small mark in the lower right. |
| Cover | 9 | Front or back cover. |
| Series note | 3 | Front matter on the series. |
| Catalogue | 4 | Related publications. |
| Distribution | 11 | Order information or distribution addresses. |
| Definition diagram | 2 | Some diagram labels have incorrect character mappings. |

Check the definitions on SSR-2/1 (Rev. 1) physical page 89 and SSR-3 physical page 143. Verify the diagram branches against each original independently. Do not infer a hierarchy from the extracted label order. Keep all flagged pages and original evidence intact.

Call `page_screen(original, pages)` with every physical page in the proposed evidence span. A single flagged page returns `hold`. A different or view-only original returns `unreviewed`. A known span without flags returns `no_flag`. This is a quality veto, never permission or expert acceptance. Apply it before any future candidate processing. The other 2,378 pages can still contain defects. No expert established paragraph completeness or semantic correctness.

## Restart and location test

The initial replay assertion incorrectly used archive order. The guide files exposed the difference between archive order and series order. The corrected check used the verified register, requested the batch in reverse and confirmed the returned citation order and all 23 already-imported outcomes. No source opener ran. No files were renumbered.

A fresh database restored from a backup used a separate copy of the stopped versioned object store on the same host. All 23 originals matched byte for byte. The restore reproduced the first line, physical page and box for all 259 sampled literal results. Ten spanned more than one line. Independent Poppler word boxes and MuPDF image regions confirmed 251 whole matches and eight partial matches. A separate run with whole-word matching confirmed 259 of 259 sampled locations. Both searches used one query per publication and up to 12 results. A whole-word run can return later results to fill the limit. These samples do not measure recall or meaning.

Next, test independent stores and stale-state recovery in TASK-003-E2. Keep scope and inference tests separate in TASK-003-D. Resume guide intake at GSG-5 and NSS No. 8-G (Rev. 1) in TASK-002-N. Keep private files, derived text, search data, credentials and backups out of Git.
