# Compare digital PDF editions and record a replacement

A file import creates an immutable revision. It never selects the applicable publication. An operator must confirm that a replacement belongs to the same document and record the decision. A new ISBN or a later upload is insufficient.

## Preview the evidence

Apply migrations 0001 through 0020. Use the [approved PDF importer](PDF_IMPORT.md) for each file. Grant the same reader access to both revisions. Use the READER account and a read-only original store. No AI or OCR runs.

```python
from infrastructure.pdf_revisions import compare_pdf

delta = compare_pdf(reader_db, reader_store, previous_id, replacement_id)
print(delta.context_fields)
for change in delta.changes:
    print(change.number, change.kind, change.changed_fields)
```

The preview checks both grants before fetching either object. It verifies the original bytes, revision identities and stored reading orders. The result contains ordered statement IDs for each side. Resolve the statements in the matching revision with `source.locate(statement_id)` to see physical lines, page numbers and coordinates. Keep the result private. Preview does not write to PostgreSQL.

### Comparison rules

| Result | Interpretation and action |
|---|---|
| unchanged | Wording, context, line division and coordinates agree. Retain the evidence link. |
| moved | Page, line or box changed. Retain the wording without extracting it again. |
| reflowed | Line breaks changed but the joined text is identical. Keep every old and new statement ID. |
| changed | A unique printed paragraph number ties two different texts together. Check both. |
| context | Identical text has a different heading, block context or document metadata. Reassess the replacement. |
| added or removed | No unique counterpart exists. Evaluate eligible additions. Retain historical evidence for removals. |
| review | The reading order is uncertain or the key is ambiguous. Do not guess an alignment. |

Profile 2 includes [section ancestry, table coordinates and note context](STRUCTURE.md). Changed pictures require inspection even if the caption stayed the same.

The comparison preserves case, punctuation, numeric signs, units and interior spaces. A line boundary contributes one space. A unique paragraph number aligns changes. Unnumbered blocks require a unique exact match of type and text. A renumbered passage can therefore appear as a removal and an addition. The retained mapping is for evidence tracking. It does not transfer an expert decision or prove semantic equivalence.

The context check includes applicability, authority, jurisdiction, regulatory status, language, publisher, series, title and authors. Edition keys and file fingerprints identify revisions. They do not by themselves justify running extraction again.

Only affected English paragraphs reach the controlled grammar. It compares the earlier clause when the text changes. The fields can include modality, polarity, conditions, exceptions and quantities. The report keeps proposed rule-derived atoms with exact evidence, separately from accepted knowledge. A clause outside the grammar goes to review. Inspect missing body pages and the review list before drawing conclusions. This is a document comparison, with no automatic decision on regulatory effect.

## Record a reviewed replacement

Use a trusted operator session with the same private database as the reader. Keep the operator connection out of the reader service. Use a unique request UUID and retain it for retries. The reason must describe the operator's decision.

```python
from infrastructure.pdf_revisions import Supersession, supersede_pdf

request = Supersession(request_id=change_id, previous=previous_id,
                       replacement=replacement_id, reason=review_reason)
report = supersede_pdf(admin, reader_db, reader_store, request)
print(report.impact.atoms, report.impact.relationships, report.impact.inferences)
```

The operator transaction locks the active file permissions, reader identity, grants and document. It repeats the comparison and records one event with the reader UUID, operator login, reason, time and private report. No application service has direct access to the event table. A retry under the same identities with the same input returns the original report after the permission checks. A conflicting retry, fork or cycle fails. A failed transaction leaves the previous state intact.

Use one linear sequence for each document. A corrected issuance can have an earlier file's bytes with a new issuance key. Record it as a new approved revision when the source supports that decision. Do not remove historical events. Before deployment, back up source objects and PostgreSQL together. If rollback is necessary, stop new decisions and restore a separate copy for reconciliation. Older search clients cannot identify supersession. Do not use them for current guidance.

## Inspect the affected records

The [impact query](../infrastructure/postgresql/revision_impact.sql) starts from affected old statements, including both evidence roles. It follows retained mappings back to earlier editions so a change after a layout-only revision still reaches prior evidence. It finds exact atom versions, concept memberships, relationship versions, inference premises, conclusions and further dependents. An affected concept does not automatically invalidate all other members. The query visits each typed version once, even with cycles.

The report is a snapshot of the graph at decision time. It is a review list. It does not invalidate earlier conclusions, merge proposed atoms into the graph or change external indexes. Later graph writes and model-based revalidation remain separate work.

## Retrieve historical evidence

```python
from infrastructure.pdf_revisions import revision_history
from infrastructure.pdf_search import search_pdf

history = revision_history(reader_db, previous_id)
print(history.state, history.applicability, history.regulatory_status, history.superseded_at)
result = search_pdf(reader_db, reader_store, previous_id, phrase, include_superseded=True)
```

An unlinked file has no recorded replacement history. The latest recorded file is the last one in this local chain. A superseded file yields no ordinary search hits. Select historical search explicitly to retrieve its earlier wording. The original revision retains its own grants and scope. A reader can see the status of an authorized edition without learning the identity or contents of a restricted successor. Withdrawal of the successor never silently reinstates an older edition. The timestamps represent local decisions. Check the source separately for effective dates.

## Development evidence on 2026-12-18

The [four test editions](../evaluation/revision_reference.py) are self-authored. Each contains four numbered paragraphs.

| Transition | New rule proposals | Observation |
|---|---:|---|
| A to B | 0 | One paragraph moved and another went from two lines to one. |
| B to C | 1 | Paragraph 1.2 changed from “shall” to “should”. The fixture graph identified three atom versions, one concept, two relationship versions and three inferences. |
| C to D | 4 | Identical original bytes had a new issuance and changed applicability from Site A to Site B. |

[Integration tests](../tests/test_pdf_revisions.py) also cover withdrawals, separate readers, uncertainty, evidence on a former continuation line, changed quantities, negation, protected history, concurrent requests, transaction rollback and a PostgreSQL backup and restore. These tests contain no IAEA publication text.
