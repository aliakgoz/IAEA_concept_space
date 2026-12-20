from collections import Counter

import pytest

from core.knowledge_model.source import OriginalContent, SourceIntegrityError
from infrastructure.iaea_files import reviewed_files
from infrastructure.iaea_page_review import PAGES, REGIONS, diagrams, page_screen, reviews


def test_guide_wave_keeps_prior_slots_and_order():
    files = reviewed_files()
    assert files[15].code == "NSS No. 20"
    assert [f.code for f in files[19:26]] == [
        "GS-G-2.1", "GS-G-3.5", "GSG-1", "GSG-2", "GSG-3", "NSS No. 2-G (Rev. 1)", "NSS No. 7"]
    assert sum(f.pages for f in files[:19]) == 1946
    assert sum(f.pages for f in files[19:26] if f.copy_allowed) == 808


def test_all_review_flags_are_edition_bound(tmp_path):
    records = reviews()
    assert len(records) == 27
    assert sum(len(r.flagged) for r in records[:16]) == 96
    assert sum(len(r.flagged) for r in records[16:23]) == 32
    assert sum(len(r.no_terms) for r in records) == 123
    assert sum(len(r.replacement) for r in records) == 15
    assert Counter(k for r in records for k, group in r.kinds.items() for _ in group) == {
        "white": 70, "trace": 29, "crop_mark": 2, "print_mark": 14, "cover": 10, "catalogue": 5,
        "distribution": 11, "series_note": 4, "definition_diagram": 2}
    for row, file in zip(records, (f for f in reviewed_files() if f.copy_allowed), strict=True):
        for page in range(1, file.pages + 1):
            assert page_screen(file.original, (page,)) == ("hold" if page in row.flagged else "no_flag")
    broken = tmp_path / "review.jsonl"
    broken.write_bytes(PAGES.read_bytes().replace(b"white", b"cover"))
    with pytest.raises(SourceIntegrityError, match="Unreviewed"):
        reviews(broken)


def test_screen_rejects_bad_evidence_and_keeps_diagrams_on_hold():
    files = {v.code: v for v in reviewed_files()}
    for code, n in (("SSR-2/1 (Rev. 1)", 89), ("SSR-3", 143)):
        original = files[code].original
        assert page_screen(original, (n - 2,)) == "no_flag"
        assert page_screen(original, (n - 2, n)) == "hold"
        assert page_screen(original, (n, n + 1)) == "hold"
        for bad in ((), (0,), (True,), (n, files[code].pages + 1)):
            with pytest.raises(SourceIntegrityError):
                page_screen(original, bad)
    assert page_screen(files["SSR-1"].original, (1,)) == "unreviewed"
    assert page_screen(OriginalContent.from_bytes(b"other"), (1,)) == "unreviewed"
    first = reviews()[0]
    first.kinds.clear()
    assert page_screen(files["SF-1"].original, (1,)) == "hold"
    for kinds in ({"white": (0,)}, {"white": (1,), "cover": (1,)}, {"trace": (2, 1)}):
        with pytest.raises(SourceIntegrityError):
            first.model_copy(update={"kinds": kinds, "no_terms": (), "replacement": ()}).check(10)


def test_following_guides_and_held_source_regions(tmp_path):
    files, records = reviewed_files(), reviews()
    assert [(row.code, row.isbn, row.pages) for row in files[26:28]] == [
        ("GSG-5", "9789201024145", 80), ("NSS No. 8-G (Rev. 1)", "9789201034199", 52)]
    assert sum(f.pages for f in files[:26] if f.copy_allowed) == 2506
    assert sum(len(r.flagged) for r in records[:25]) == 137
    assert [r.flagged for r in records[23:25]] == [{8, 74, 77, 78}, {1, 2, 48, 50, 51}]
    a, b = diagrams()
    assert [(d.code, d.page, d.printed, d.scope) for d in (a, b)] == [
        ("SSR-2/1 (Rev. 1)", 89, 65, "plant_design"), ("SSR-3", 143, 123, "research_facility_design")]
    assert a.regions[0].symbols != b.regions[0].symbols
    assert a.state == b.state == "hold"
    for d in (a, b):
        with pytest.raises(SourceIntegrityError, match="branches"):
            d.model_copy(update={"regions": d.regions[1:]}).check()
        with pytest.raises(SourceIntegrityError, match="box"):
            d.model_copy(update={"height": 10.0}).check()
    bad = tmp_path / "changed.jsonl"
    bad.write_bytes(REGIONS.read_bytes().replace(b"plant_design", b"research_facility_design"))
    with pytest.raises(SourceIntegrityError, match="Unreviewed"):
        diagrams(bad)


def test_next_two_guide_editions_and_crop_marks():
    files, records = reviewed_files(), reviews()
    assert [(f.code, f.isbn, f.pages) for f in files[28:]] == [
        ("GSG-6", "9789201028174", 68), ("NSS No. 9-G (Rev. 1)", "9789201051196", 116)]
    assert [r.flagged for r in records[25:]] == [{8, 46, 52, 56, 62, 65, 66}, {80, 84, 114}]
    assert records[-1].kinds["crop_mark"] == (80, 84)
    assert sum(len(r.flagged) for r in records) == 147
    assert all(set(r.no_terms) == r.flagged and not r.replacement for r in records[25:])


@pytest.mark.parametrize("index,top", [(0, 285.0), (1, 337.0)])
def test_measured_dividers_reconstruct_branches_without_releasing_holds(index, top):
    diagram = diagrams()[index]
    # Observed in separate 288 dpi grayscale renders. Both sets share relative offsets.
    rules = tuple((x, top + offset, top + 166.25) for x, offset in (
        (58.25, 0), (135.75, 36), (212.75, 0), (290.0, 36), (342.625, 82.25), (395.25, 0)))
    assert diagram.compare_layout(rules) == (None, 0, 0, 1, 1, 2, 2, 6, 6)
    assert diagram.state == "hold"
    for bad in (rules[1:], rules[::-1], rules[:2] + ((212.75, top + 60, top + 166.25),) + rules[3:],
                rules[:4] + ((320.0, top + 82.25, top + 166.25),) + rules[5:],
                rules[:-1] + ((395.25, top, top + 163),)):
        with pytest.raises(SourceIntegrityError, match="geometry"):
            diagram.compare_layout(bad)
    regions = list(diagram.regions)
    regions[3], regions[5] = (regions[3].model_copy(update={"box": regions[5].box}),
                              regions[5].model_copy(update={"box": regions[3].box}))
    with pytest.raises(SourceIntegrityError, match="geometry"):
        diagram.model_copy(update={"regions": tuple(regions)}).compare_layout(rules)
