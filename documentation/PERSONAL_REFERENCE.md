# Personal reference check on 2026-12-18

This run used the [IAEA published register](IAEA_HIERARCHY.md), the IAEA English collection and IAEA publication links. This public project stores only the [identity manifest](../data/iaea/hierarchy-2026-12-18/english-files.jsonl), test results and code. Keep originals, searchable derivatives, credentials, reader grants and private receipts out of version control.

This section documents the initial run. See the [guide follow-up](GUIDE_REVIEW.md) for the extended manifest and latest checks.

## Scope and evidence

The IAEA [publication rules](https://www.iaea.org/publications/rights-and-permissions) describe personal downloads and copies, separate third-party rights, and licensing and attribution for AI applications. [NUCLEUS terms](https://nucleus.iaea.org/Pages/Others/Terms-Of-Use.aspx) also reserve specific material restrictions. This run was limited to private reference and literal navigation. The operator recorded local collection only for the reviewed files with copying enabled. There was no grant for AI, remote model use or redistribution. No GPU, inference, OCR, upload to a model, publication of the originals or generation of knowledge atoms occurred.

| Group in the reviewed register | Checked | Private text imports | Physical pages imported |
|---|---:|---:|---:|
| SF-1 and GSR Parts 1–7 | 8 | 8 | 921 |
| Specific Safety Requirements | 7 | 5 | 609 |
| Nuclear Security Fundamentals and Recommendations | 4 | 3 | 168 |
| Total | 19 | 16 | 1,698 |

All 19 English files together have 1,946 physical pages. The personal reference test covered SF-1 first, then all seven GSR parts, the SSR entries and the separate NSS levels. SSR-1, SSR-4 and NSS No. 20 are view-only in this file set. Do not extract them. Physical PDF numbers include front and back matter. They can differ from printed page labels and catalogue page counts. The first group of 19 is not a measure of other IAEA collections.

The original SHA-256 and byte count, publication code, revision, language, ISBN, source URL, physical page count, encryption and copy flags are recorded. Poppler pdfinfo 26.05.0 checked access without a password. An encryption marker can occur when a publisher prevents modification but permits reading and copying. The parser accepts such a file only when its exact identity has a positive review. The original bytes go unchanged to the isolated Docling reader. Unreviewed encryption markers and any reviewed copy restriction fail before parsing. The import operator must still approve the individual file. The manifest creates no grants.

The ISBN field is the reviewed bibliographic identifier. SF-1 uses ISBN-10. The IAEA [catalogue for NSS No. 14](https://www.iaea.org/publications/8616/nuclear-security-recommendations-on-radioactive-material-and-associated-facilities) resolves a printed identifier discrepancy. A citation can link to another IAEA host. Preserve the actual acquisition link on the file revision.

## Verification and recovery

Use the locked application environment. The first command lists the file manifest. The second checks original bytes in a trusted, private directory with names 01.pdf through 26.pdf (01–19 for this initial run) in manifest order.

```sh
python -m infrastructure.iaea_files
python -m infrastructure.iaea_files --directory /private/numbered
```

Neither command contacts a publisher or changes data. An unavailable or changed file requires review. Register the [current citations](IAEA_HIERARCHY.md), follow the [operator procedure](PDF_IMPORT.md) and use the [batch importer](PDF_BATCH.md) for permitted inputs. Keep AI and redistribution disabled. Distinct SOURCE and READER identities control storage and retrieval.

- Native extraction produced 79,101 line statements, 65,032 reading blocks, 16 revisions and 16 registration events. These are layout records. They do not establish correctness or regulatory meaning.
- The parser now uses the visible crop origin for both text and image coordinates. A test uses a known offset and a printed baseline. GSR Part 3 required 37,442 lines on 471 pages. The bounded long-file profile applies only to reviewed copies above 400 pages. Smaller caller limits remain in force. Other files retain the 30,000-line default.
- A new database restored from a private backup reproduced 180 sampled literal matches, including their first-line page and box, against the restarted versioned object store. All 16 objects matched their original SHA-256 and bytes. Reversing the batch returned 16 completed results without opening any input. The original store remained on the same host. Independent storage recovery is still a separate test.
- The sample used one English query per imported publication and up to the first 12 results. Independent Poppler word locations and MuPDF rendered regions confirmed 172 whole-term matches and eight substring matches. Four results crossed lines. SF-1 returned three matches for “safety culture” on physical pages 22 and 27. Use the optional `whole_words=True` setting to suppress partial word matches. Preserve numeric checks. The sample is a location test, not a recall estimate or an expert review.

## Private page lookup

The separate private lookup compares Docling, Poppler and MuPDF on the same page. A term needs two matching readers. The index records English words of 2–64 letters and physical page numbers, without page text or word order. Search checks that all terms occur on the same page. It does not enforce adjacency, interpret tables or support numerical claims.

There were 168,675 term-page pairs on 1,619 pages. The initial review flagged 96 pages with no confirmed tokens, high reader disagreement, an empty reader or replacement symbols. Of the 79 pages with no confirmed tokens, 53 rendered entirely white at 144 dpi. Keep the others for review. A page with no searchable words can contain meaningful graphics or symbols. Twelve pages still have replacement symbols in the primary native layer. Preserve this evidence and inspect the original for important results. TASK-002-M reviewed these flags.

The local measurement used Poppler 26.05.0 and MuPDF through PyMuPDF 1.26.6 as independent checks. They are outside the production dependency locks. CI verifies the reader and consensus logic using self-authored fixtures and metadata. It makes no live publication requests.
