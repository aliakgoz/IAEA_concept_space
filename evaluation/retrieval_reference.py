"""Frozen, self-authored development set. No statements from a publisher."""

from dataclasses import dataclass

from core.knowledge_model.bibliography import Citation
from core.knowledge_model.source import OriginalContent, Permission, SourceDocument, SourceRights
from evaluation.layout_reference import Line, make_document

VERSION = "archive-retrieval/1"
DOCUMENT = SourceDocument(key="example.test:retrieval-control")
CITATION = Citation(
    code="LOCAL-SEARCH", title="Test archive instructions", series="Self-authored test set",
    publisher="Local test archive", year=2026, isbn="9780000000019",
    source_url="https://example.test/retrieval.pdf",
)
RIGHTS = SourceRights(collection=Permission.ALLOWED, ai_processing=Permission.PROHIBITED,
                      redistribution=Permission.UNKNOWN, basis="Local development test only")
PDF = make_document([
    [
        Line("h", 44, 371, "Review", 19),
        Line("a", 44, 322, "1.1. The review team shall keep the signed form."),
        Line("b", 44, 275, "1.2. The review team shall not keep the draft form."),
        Line("c", 44, 224, "1.3. The custodian should check the archive index."),
        Line("d", 44, 171, "1.4. The custodian may release the file unless a hold applies."),
        Line("e", 44, 72, "1.5. The desk shall record the"),
    ],
    [
        Line("end", 44, 373, "date of receipt."),
        Line("h2", 44, 315, "Retention", 19),
        Line("f", 44, 262, "2.1. The office shall keep copies for 10 days."),
        Line("g", 44, 211, "2.2. The office shall keep copies for 10 hours."),
        Line("h", 44, 159, "2.3. The office shall keep copies for 110 days."),
        Line("i", 44, 108, "2.4. For Site A, the clerk shall check the label."),
        Line("j", 44, 60, "2.5. For Site B, the clerk may check the label."),
    ],
    [
        Line("k", 44, 316, "3.1. The clerk should keep the re-"),
        Line("l", 44, 298, "issued copy."),
        Line("m", 44, 235, "3.2. Staff may return the original."),
    ],
])
ORIGINAL = OriginalContent.from_bytes(PDF)


@dataclass(frozen=True)
class Query:
    key: str
    group: str
    phrase: str
    expected: tuple[str, ...]
    number: str | None = None


# Targets are intended evidence for each information need, including nonverbatim requests.
# Empty tuples require abstention. No joining of uncertain text or separate paragraphs.
QUERIES = (
    Query("q01", "exact", "keep the signed form", ("1.1",)),
    Query("q02", "exact", "RECORD   THE date of receipt", ("1.5",)),
    Query("q03", "exact", "the archive index", ("1.3",)),
    Query("q04", "exact", "return the original", ("3.2",)),
    Query("q05", "paraphrase", "retain the signed form", ("1.1",)),
    Query("q06", "paraphrase", "log the arrival date", ("1.5",)),
    Query("q07", "paraphrase", "verify the archive index", ("1.3",)),
    Query("q08", "paraphrase", "hand back the original", ("3.2",)),
    Query("q09", "polarity", "shall not keep the draft form", ("1.2",)),
    Query("q10", "polarity", "shall keep the draft form", ()),
    Query("q11", "polarity", "shall not keep the signed form", ()),
    Query("q12", "polarity", "release the file unless a hold applies", ("1.4",)),
    Query("q13", "quantity", "10 days", ("2.1",)),
    Query("q14", "quantity", "10 hours", ("2.2",)),
    Query("q15", "quantity", "for 110 days", ("2.3",)),
    Query("q16", "quantity", "0 days", ()),
    Query("q17", "scope", "For Site A, the clerk shall check", ("2.4",)),
    Query("q18", "scope", "For Site B, the clerk shall check", ()),
    Query("q19", "scope", "check the label", ("2.5",), "2.5"),
    Query("q20", "scope", "check the label", ("2.4", "2.5")),
    Query("q21", "exclusion", "signed form. The review team", ()),
    Query("q22", "exclusion", "keep the re-issued copy", ()),
    Query("q23", "exclusion", "issued copy", ()),
    Query("q24", "exclusion", "signed form", (), "1.2"),
)
