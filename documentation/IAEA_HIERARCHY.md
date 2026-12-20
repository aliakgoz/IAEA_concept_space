# IAEA publication hierarchy

Use only IAEA publications, catalogues and registers to select and classify IAEA documents. This dated inventory covers two series. It does not estimate the number of publications in other IAEA collections. NROKS is independent of the IAEA.

## Authority and scope

1. The [IAEA committee status report](https://nucleus.iaea.org/sites/committees/Policy%20Documents/status.pdf) is the authority for published entries and replacements. The report reviewed on 2026-12-18 was updated on 2026-11-06. Its 66 pages have SHA-256 `6c009998a62f844549d9e5a1d3cca4dc022e1570d2c57241d49e3a14a271bbb1`. The URL can change in place. Check the edition before relying on page links.
2. Read only the existing publications column. Use the title level and the subject heading, keeping the printed page number. Exclude preparations, planned counts, historic editions named in notes and the cross-reference tables. Preserve each revision code, including older guide prefixes that remain in force. Subject appearances total 220. Deduplication by full code leaves 185 entries with 35 additional subject references.
3. Compare with [IAEA electronic publications](https://nucleus-apps.iaea.org/nss-oui/collections/publishedcollections) with previous versions excluded. Use the full identifier and revision, never a title substring. Keep portal dates separate from the printed edition year. Electronic index positions control the local order within each level. The two series are independent. Processing Safety Standards first in a mixed batch is a project choice.
4. Use the [IAEA English collection](https://nucleus.iaea.org/sites/committees/Policy%20Documents/Forms/AllItems.aspx?RootFolder=%2Fsites%2Fcommittees%2FPolicy%20Documents%2FComplete%20Collections%20of%20Safety%20Standards%2FComplete%20collection%20English&FolderCTID=0x012000C3CAF4756EE8EF4D88662CFAE0FA6AAF&View=%7BFECCE3F8-316C-45CE-B0B0-68C96D583EC4%7D) linked via page 66 for all 136 safety PDFs. Match each family, number, part and revision exactly. For security publications use the English links from the status report. All 184 distinct English PDF URLs returned HTTP 200 and `application/pdf` on a direct HTTPS HEAD check on 2026-12-18. No redirect was followed. This check does not validate the bytes of an edition. [NSS No. 1 on page 59](https://nucleus.iaea.org/sites/committees/Policy%20Documents/status.pdf#page=59) is available on request. Keep the record without a download link.

## Published series

[Safety Standards](https://nucleus.iaea.org/sites/committees/Policy%20Documents/status.pdf#page=2) have three levels. Page 3 reports 136 published standards.

| Level | Publications | Treatment |
|---|---:|---|
| Safety Fundamentals | 1 | Start with SF-1. |
| Safety Requirements | 14 | Seven GSR parts, then seven SSR publications. Both groups are at the same level. SSR-2/1 and SSR-2/2 are separate. SSR-6 uses Rev. 2. |
| Safety Guides | 121 | 20 GSG, 94 SSG and seven guides with earlier prefixes. Preserve current GS-G, RS-G, TS-G and WS-G identifiers. |

[Nuclear Security Series](https://nucleus.iaea.org/sites/committees/Policy%20Documents/status.pdf#page=52) has four levels. The total of 49 comes from enumerating published entries in this register.

| Level | Publications | Treatment |
|---|---:|---|
| Nuclear Security Fundamentals | 1 | Start with NSS No. 20. |
| Nuclear Security Recommendations | 3 | NSS Nos 13, 14 and 15. |
| Implementing Guides | 22 | Include earlier codes without a G suffix. |
| Technical Guidance | 23 | Include the request-only record. |

The [reviewed register](../data/iaea/hierarchy-2026-12-18/records.jsonl) contains 681 language listings for 185 publications. English has 185 entries, Chinese 152, Russian 114, Spanish 96, French 79 and Arabic 55. The 496 non-English links are the IAEA references from the status report. Five lead to publication pages. They have not been individually checked for availability. An absent language link establishes no conclusion about a translation.

## Reconciliation

The 213 electronic entries include 16 sections and appendices of SSG-26 (Rev. 1). Keep all 16 links on one guide. Of the resulting 198 groups, 11 are other collections (eight TDL entries, TECDOC No. 1801 and two TRS records). Three more are superseded. Page 9 identifies GSG-20 as the successor to GS-G-3.1. Page 55 identifies NSS No. 48-T as the successor to Nos 4 and 16. Retain the [14 exceptions](../data/iaea/hierarchy-2026-12-18/exceptions.jsonl) outside both work queues. The remaining 184 match the status register. Its one additional entry is NSS No. 1.

Use status headings for titles unless the IAEA publication indicates a correction. The electronic title resolves variants for GSG-11, GSG-14, SSG-21, SSG-45, SSG-81, SSR-4, NSS Nos 13, 20 and 45-T. Retain the register wording for SSG-63 and NSS No. 34-T. Use the English collection title for WS-G-5.1. Preserve the existing ISBN citations unchanged. Use the printed edition ISBN where checked, separately from digital edition identifiers. For NSS No. 14 use the [IAEA catalogue](https://www-pub.iaea.org/PublicationsCatalogue/SubjectBrochures/NS-Brochure-Web.pdf#page=24) instead of the misprinted ISBN prefix.

Seventeen of the original 18 pilot citations belong to the two series. TECDOC-1814 remains a separate citation. The added ISBN records cover SSR-1, SSR-2/2 (Rev. 1), SSR-3, SSR-4, SSR-6 (Rev. 2) and NSS Nos 14 and 15. The [first guides](GUIDE_REVIEW.md) add verified ISBNs for GS-G-2.1, GS-G-3.5, GSG-1, GSG-2 and NSS No. 2-G (Rev. 1). Other entries remain fully searchable without an inferred ISBN. Historical DOI discovery is inactive and contributes no identifiers, membership or priorities here.

## Reproduce and check

Run with the locked application environment. All commands use the reviewed local data. They make no requests to a publication server.

```sh
python -m infrastructure.iaea_hierarchy --summary
python -m infrastructure.iaea_hierarchy --find "GSR Part 2"
python -m infrastructure.iaea_hierarchy --find "Safety Case"
```

Back up the database. Apply migrations through 0020. Use the CATALOGUE login for registration, then switch to the private SOURCE login for readiness.

```sh
python -m infrastructure.iaea_hierarchy --register
python -m infrastructure.pdf_batch --hierarchy
```

Migration 0020 keeps immutable register rows separate from ISBN citations and file permissions. Registration verifies digests and content in one transaction. On an upgraded pilot copy the first run added 185 register rows and seven ISBN citations. A second run added zero. The guide update retained the earlier version in the database and added five ISBNs. A further [two official guide checks](GUIDE_REVIEW.md) raised the current total to 31 in-scope ISBN citations. A pilot with 17 matching citations adds 14 on the first registration and zero on replay. Tests cover rollback on a conflicting row, withheld files and reversed manifests. See [the tests](../tests/test_iaea_hierarchy.py).

For the next edition retain the old register. Repeat the official checks in a new directory and compare full codes, page references, subjects, language and portal links. Review replacements, missing entries and new links before updating the pinned digests and tests. Preserve historic citations. Never infer file collection, model use, external processing or redistribution rights from a catalogue link. See the [separate personal reference check](PERSONAL_REFERENCE.md) starting with SF-1. File-specific review precedes any [import](PDF_IMPORT.md).
