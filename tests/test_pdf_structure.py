"""Compare profile 2 with independently authored page geometry and expected links."""

import os
from dataclasses import replace
from uuid import UUID, uuid4

import pytest

from core.knowledge_model.pdf import PdfLayout, PdfSource
from core.knowledge_model.source import OriginalContent, Permission, SourceDocument, SourceRevision, SourceRights
from core.knowledge_model.structure import StructuredOrder
from core.source_traceability.reading import build_order
from core.source_traceability.revisions import compare_blocks
from core.source_traceability.structure import build_structure
from evaluation.layout_reference import make_document
from evaluation.structure_reference import ANCESTRY, IMAGE, PAGES, ROWS, example
from infrastructure.pdf_parser import parse_pdf
from infrastructure.pdf_search import search_pdf

requires_reader = pytest.mark.skipif(not os.environ.get("ESKU_PDF_PYTHON"), reason="Native PDF tests")


def source(raw):
    revision = SourceRevision(
        document_id=SourceDocument(key="test:archive").id, edition_key="sample",
        original=OriginalContent.from_bytes(raw), media_type="application/pdf",
        title="Review", language="en", rights=SourceRights(
            collection=Permission.ALLOWED, basis="Self-authored development fixture",
        ),
    )
    text = parse_pdf(raw)
    return PdfSource(revision, raw, PdfLayout(
        revision_id=revision.id, citation_id=UUID(int=1), text=text, quality=text.quality(),
    ))


@pytest.fixture(scope="module")
def sample():
    return source(example())


def identify(doc):
    named = {}
    for anchor in doc.anchors():
        x, y, _, top = anchor.box
        expected, = (l for l in PAGES[anchor.page - 1] if abs(x - l.x) < 0.02 and y < l.y < top)
        named[anchor.statement.id] = expected.key
        assert doc.resolve(anchor.fragment) == anchor.fragment.text
        native = doc.layout.text.pages[anchor.page-1].lines[anchor.line-1]
        assert native.text == " ".join(expected.text.split())
    assert len(set(named.values())) == len(named) == 34
    return named


@requires_reader
@pytest.mark.parametrize("reverse", [False, True])
def test_source_positions_ancestry_and_cells(sample, reverse):
    doc = source(make_document([list(reversed(p)) for p in PAGES], figure_pages=(3,))) if reverse else sample
    names = identify(doc)
    legacy = build_order(doc)
    assert legacy.review_count == 24
    plan = build_structure(doc)
    assert build_order(doc) == legacy and not doc.layout.text.ocr
    assert StructuredOrder.model_validate_json(plan.model_dump_json()) == plan
    assert len(plan.blocks) == 34 and not plan.review_count
    blocks = {names[b.statements[0]]: b for b in plan.blocks}
    assert len(blocks) == len(plan.blocks)
    paths = plan.paths()
    for name, ancestors in ANCESTRY.items():
        assert paths[blocks[name].id] == tuple(blocks[k].id for k in ancestors)
    assert blocks["note"].kind == "footnote" and names[blocks["note"].target] == "b3"
    assert blocks["eq"].kind == "equation" and blocks["eq"].number == "3"
    assert blocks["fig"].kind == "figure" and blocks["fig"].image == IMAGE
    assert blocks["ref"].kind == "reference" and blocks["ref"].number == "1"
    assert names[blocks["continued"].target] == "table"
    assert [k for k, b in blocks.items() if b.cell] == [
        f"{prefix}{col}" for prefix, row in ROWS for col in (1, 2, 3)
    ]
    for i, (prefix, row) in enumerate(ROWS):
        for col in (1, 2, 3):
            b = blocks[f"{prefix}{col}"]
            cell = b.cell
            segment = 1 if i < 3 else 2
            assert b.kind == ("cell" if row else "column")
            assert (cell.segment, cell.row, cell.column) == (segment, row, col)
            assert names[cell.caption] == "table"
            assert names[cell.header] == f"h{segment}{col}"
            assert names[cell.row_label] == f"{prefix}1"
            assert paths[b.id] == paths[blocks["table"].id]


@requires_reader
def test_reject_unrelated_cell_and_unresolved_links(sample):
    plan = build_structure(sample)
    data = plan.model_dump(mode="python")
    data["blocks"][8]["cell"]["header"] = plan.blocks[7].statements[0]
    with pytest.raises(ValueError, match="outside"):
        StructuredOrder.model_validate(data)
    data = plan.model_dump(mode="python")
    data["blocks"][14]["target"] = uuid4()
    with pytest.raises(ValueError, match="Missing"):
        StructuredOrder.model_validate(data)


@requires_reader
def test_incomplete_structure_goes_to_review():
    raw = example(s1="5.2. Review", h23="Weeks", a3="10 days [a]", fig="Figure 1. Archive label.")
    doc = source(raw)
    pages = tuple(page.model_copy(update={"images": None}) for page in doc.layout.text.pages)
    layout = doc.layout.model_copy(update={"text": doc.layout.text.model_copy(update={"pages": pages})})
    prior = PdfSource(doc.revision, raw, layout)
    plan = build_structure(prior)
    issues = [b.issue for b in plan.blocks if b.issue]
    damaged = {prior.locate(b.statements[0]).fragment.text
               for b in plan.blocks if b.issue == "missing-parent"}
    assert damaged == {"Review", "Retention", "Counts", "The archive shall retain the register.",
                       "The reviewer shall sign the report.", "A and B count two distinct groups."}
    assert issues.count("uncertain-table") == 10
    assert "unresolved-note" in issues and "uncertain-figure" in issues
    assert not any(b.kind in ("continuation", "figure", "footnote") for b in plan.blocks)
    assert not any(b.cell and b.cell.segment == 2 for b in plan.blocks)


@requires_reader
def test_displaced_or_incomplete_rows_are_not_cells():
    first = [replace(l, x=141) if l.key == "b2" else l for l in PAGES[0]]
    second = [l for l in PAGES[1] if l.key != "c3"]
    doc = source(make_document((first, second)))
    plan = build_structure(doc)
    assert not any(b.cell for b in plan.blocks)
    assert sum(b.issue == "uncertain-table" for b in plan.blocks) == 19


@requires_reader
def test_outer_heading_and_note_change_affect_descendants(sample):
    names = identify(sample)
    plan = build_structure(sample)
    changed = source(example(s="1. Other controls", note="[a] Count calendar days."))
    delta = compare_blocks(sample, plan, changed, build_structure(changed))
    kinds = {names[c.before[0]]: c.kind for c in delta.changes if c.before}
    assert kinds["s"] == kinds["note"] == "changed"
    assert all(kinds[k] == "context" for k in ("s1", "s11", "body", "table", "c3", "eq", "next"))
    assert all(kinds[k] == "unchanged" for k in ("other", "marker", "refs", "ref"))
    assert kinds["fig"] == "context"
    only_note = source(example(note="[a] Count calendar days."))
    delta = compare_blocks(sample, plan, only_note, build_structure(only_note))
    assert {names[c.before[0]] for c in delta.changes if not c.retained} == {"b3", "note", "fig"}


@pytest.mark.parametrize("args", [{"kinds": ()}, {"kinds": ("review",)}, {"profile": "unused"},
                                  {"kinds": ("cell",), "profile": "reading-order/1"}])
def test_no_unsupported_search_region(args):
    with pytest.raises(ValueError):
        search_pdf(None, None, UUID(int=0), "form", **args)


@requires_reader
def test_repeated_continuation_in_upper_margin_and_interrupted_table():
    # An explicit label can be mistaken for a repeated margin on later pages.
    middle = [replace(l, y=412) if l.key == "continued" else l for l in PAGES[1][:10]]
    end = [replace(l, text="Final") if l.key == "c1" else l for l in middle]
    doc = source(make_document((PAGES[0], middle, end)))
    plan = build_structure(doc)
    assert [b.cell.row for b in plan.blocks if b.kind == "cell" and b.cell.column == 1] == list(range(1, 7))
    assert not plan.headers
    assert len([b for b in plan.blocks if b.kind == "continuation"]) == 2
    # A claimed continuation after intervening prose cannot reuse the first caption.
    later = source(make_document((PAGES[0], PAGES[1], end)))
    after = build_structure(later)
    assert sum(b.issue == "uncertain-table" for b in after.blocks) == 10
    assert not any(b.cell and b.cell.segment == 3 for b in after.blocks)
