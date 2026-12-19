"""Four editions of a self-authored archive procedure. No publisher content."""

from evaluation.layout_reference import Line, make_document


def procedure(modal: str, *, wrap: bool) -> bytes:
    lines = [
        Line("log", 44, 340, "1.1. The archive shall keep the audit log."),
        Line("signature", 44, 290, f"1.2. The reviewer {modal} sign the report."),
    ]
    if wrap:
        lines += [Line("a", 44, 240, "1.3. The operator shall keep"),
                  Line("b", 44, 223, "the signed original.")]
    else:
        lines.append(Line("whole", 44, 240, "1.3. The operator shall keep the signed original."))
    lines.append(Line("label", 44, 170 if wrap else 145, "1.4. The archive should check the label."))
    return make_document([lines])


ORIGINAL = procedure("shall", wrap=True)
REFLOWED = procedure("shall", wrap=False)
REVISED = procedure("should", wrap=False)
EDITIONS = ((ORIGINAL, "Site A"), (REFLOWED, "Site A"), (REVISED, "Site A"), (REVISED, "Site B"))
