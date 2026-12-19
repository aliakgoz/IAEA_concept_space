from collections import Counter

import pytest

from core.knowledge_model.source import OriginalContent, SourceIntegrityError
from infrastructure.iaea_files import reviewed_files
from infrastructure.iaea_page_review import PAGES, page_screen, reviews


def test_guide_wave_keeps_prior_slots_and_order():
    files = reviewed_files()
    assert files[15].code == "NSS No. 20"
    assert [f.code for f in files[19:]] == [
        "GS-G-2.1", "GS-G-3.5", "GSG-1", "GSG-2", "GSG-3", "NSS No. 2-G (Rev. 1)", "NSS No. 7"]
    assert sum(f.pages for f in files[:19]) == 1946
    assert sum(f.pages for f in files[19:] if f.copy_allowed) == 808


def test_all_review_flags_are_edition_bound(tmp_path):
    records = reviews()
    assert len(records) == 23
    assert sum(len(r.flagged) for r in records[:16]) == 96
    assert sum(len(r.flagged) for r in records[16:]) == 32
    assert sum(len(r.no_terms) for r in records) == 107
    assert sum(len(r.replacement) for r in records) == 15
    assert Counter(k for r in records for k, group in r.kinds.items() for _ in group) == {
        "white": 60, "trace": 29, "print_mark": 10, "cover": 9, "catalogue": 4,
        "distribution": 11, "series_note": 3, "definition_diagram": 2}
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
