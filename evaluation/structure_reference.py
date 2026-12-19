"""An independently specified three-page layout for evidence checks."""

from dataclasses import replace

from evaluation.layout_reference import Line, make_document

# The columns are drawn out of order. Header text and row numbers below are
# expectations from the source design, not inferred from parsed coordinates.
PAGES = (
    (
        Line("s", 44, 380, "1. Archive controls", 20),
        Line("s1", 44, 340, "1.1. Review", 18),
        Line("s11", 44, 300, "1.1.1. Retention", 16),
        Line("body", 44, 264, "1.2. The archive shall retain the register."),
        Line("table", 44, 219, "Table 2. Storage periods"),
        Line("h13", 396, 187, "Period"),
        Line("h11", 44, 187, "Record"),
        Line("h12", 217, 187, "Owner"),
        Line("a2", 217, 156, "Team A"),
        Line("a1", 44, 156, "Signed copy"),
        Line("a3", 396, 156, "10 days"),
        Line("b3", 396, 125, "20 days [a]"),
        Line("b1", 44, 125, "Review log"),
        Line("b2", 217, 125, "Team B"),
        Line("note", 44, 46, "[a] Count working days only.", 9),
    ),
    (
        Line("continued", 44, 384, "Table 2 (continued)"),
        Line("h21", 44, 350, "Record"),
        Line("h23", 396, 350, "Period"),
        Line("h22", 217, 350, "Owner"),
        Line("c1", 44, 320, "Index"),
        Line("c3", 396, 320, "110 days"),
        Line("c2", 217, 320, "Team C"),
        Line("d1", 44, 290, "Draft"),
        Line("d2", 217, 290, "Team D"),
        Line("d3", 396, 290, "30 days"),
        Line("next", 44, 229, "1.3. The reviewer shall sign the report."),
        Line("s2", 44, 182, "1.2. Counts", 18),
        Line("eq", 160, 134, "N = A + B     (3)"),
        Line("explain", 44, 91, "1.4. A and B count two distinct groups."),
    ),
    (
        Line("other", 44, 375, "2. Examples", 20),
        Line("marker", 44, 323, "2.1. The label below identifies a scanned copy."),
        Line("fig", 170, 172, "Figure 1. Example of an archive label."),
        Line("refs", 44, 108, "References", 18),
        Line("ref", 44, 70, "[1] Archive desk. Internal guide, 2026."),
    ),
)

# Ordered physical line keys, section parents, table coordinates and footnote targets.
ANCESTRY = {
    "s": (), "s1": ("s",), "s11": ("s", "s1"), "s2": ("s",), "other": (), "refs": (),
    "body": ("s", "s1", "s11"), "next": ("s", "s1", "s11"), "table": ("s", "s1", "s11"),
    "continued": ("s", "s1", "s11"), "note": ("s", "s1", "s11"),
    "eq": ("s", "s2"), "explain": ("s", "s2"),
    "marker": ("other",), "fig": ("other",), "ref": ("refs",),
}
ROWS = (("h1", 0), ("a", 1), ("b", 2), ("h2", 0), ("c", 3), ("d", 4))
IMAGE = (204, 200, 396, 240)


def example(**edits):
    pages = [
        [replace(line, text=edits.get(line.key, line.text)) for line in lines]
        for lines in PAGES
    ]
    return make_document(pages, figure_pages=(3,))
