"""Self-authored reference sheet. No dependency on the parser or its reading rules."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Line:
    key: str
    x: int
    y: int
    text: str
    size: int = 12


# Coordinates are left edges and baselines in PDF points. Drawing order deliberately
# interleaves columns and places the second line of one paragraph before its first.
BODY = (
    (
        Line("h1", 44, 358, "1. Record control", 19),
        Line("c1", 317, 311, "1.3. The custodian shall compare"),
        Line("a2", 44, 294, "form for review."),
        Line("a1", 44, 311, "1.1. The archive shall retain the signed"),
        Line("c2", 317, 294, "both copies."),
        Line("b1", 44, 249, "1.2. Reviewers should not copy"),
        Line("ia", 317, 249, "(a) Check the date."),
        Line("b2", 44, 232, "a draft into the register."),
        Line("ib", 317, 227, "(b) Check the revision."),
        Line("d1", 317, 74, "1.4. The reviewer shall keep the"),
    ),
    (
        Line("d2", 44, 374, "original signature with the file."),
        Line("h2", 44, 322, "2. Transfer checks", 19),
        Line("e1", 44, 276, "2.1. During transfer, the custodian should not remove"),
        Line("e2", 44, 259, "the label unless a supervisor agrees."),
        Line("f1", 44, 210, "2.2. The desk shall record the transfer date."),
        Line("gap", 44, 70, "2.3. A page is missing from the"),
    ),
    (),
    (
        Line("after", 44, 374, "recovered set."),
        Line("h3", 44, 320, "3. Release", 19),
        Line("g1", 44, 277, "3.1. The reviewer may return the copy."),
        Line("year", 44, 230, "2026. Archive notes"),
        Line("hyphen", 44, 179, "3.2. Check the re-"),
        Line("split", 44, 162, "issued copy."),
    ),
    (
        Line("x1", 44, 313, "Record"),
        Line("x2", 236, 313, "Date"),
        Line("x3", 420, 313, "Owner"),
        Line("x4", 44, 286, "Entry A"),
        Line("x5", 236, 286, "April"),
        Line("x6", 420, 286, "Desk A"),
    ),
)

# Reference order and paragraph boundaries were set from the intended reading,
# separately from the PDF drawing order. A scan is never interpreted here.
EXPECTED = (
    ("heading", "h1"), ("paragraph", "a1 a2"), ("paragraph", "b1 b2"),
    ("paragraph", "c1 c2"), ("item", "ia"), ("item", "ib"),
    ("paragraph", "d1 d2"), ("heading", "h2"), ("paragraph", "e1 e2"),
    ("paragraph", "f1"), ("review", "gap"), ("review", "after"),
    ("heading", "h3"), ("paragraph", "g1"), ("review", "year"),
    ("review", "hyphen"), ("review", "split"),
    *(("review", f"x{i}") for i in range(1, 7)),
)
MARGINS = (1, 2, 4, 5)
WITHOUT_BODY = (3,)


def reference_pages():
    return tuple(
        (Line(f"top{n}", 44, 416, "ARCHIVE   /   TEST COPY", 9), *body,
         Line(f"bottom{n}", 268, 16, f"Page {n} of 5", 9)) if n in MARGINS else body
        for n, body in enumerate(BODY, 1)
    )


def _scan():
    # A small packed 1-bit image of the word SCAN. No underlying text objects.
    pixels = (
        "011110011110011000100100", "100000100000100100110100",
        "011100100000111100101100", "000010100000100100100100",
        "111100011110100100100100",
    )
    return b"".join(int(s, 2).to_bytes(3, "big") for s in pixels)


def make_document(pages=None, *, figure_pages=()):
    """Generate a small valid PDF with native text and a raster-only page."""
    if pages is None:
        pages = reference_pages()
    raster = _scan()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count %d /Kids [" % len(pages)
        + b" ".join(b"%d 0 R" % (5 + 2 * i) for i in range(len(pages))) + b"] >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Type /XObject /Subtype /Image /Width 24 /Height 5 /ColorSpace /DeviceGray "
        b"/BitsPerComponent 1 /Decode [1 0] /Length %d >>\nstream\n" % len(raster)
        + raster + b"\nendstream",
    ]
    for i, lines in enumerate(pages):
        stream = bytearray()
        for line in lines:
            text = line.text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            stream += b"BT /F1 %d Tf %d %d Td (%s) Tj ET\n" % (
                line.size, line.x, line.y, text.encode("ascii"),
            )
        if not lines or i + 1 in figure_pages:
            stream += b"q 192 0 0 40 204 200 cm /Im1 Do Q\n"
        objects.extend((
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 440] "
            b"/Resources << /Font << /F1 3 0 R >> /XObject << /Im1 4 0 R >> >> "
            b"/Contents %d 0 R >>" % (6 + 2*i),
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"endstream",
        ))
    data = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(b"%010d 00000 n \n" % len(data))
        data += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    size = len(objects) + 1
    return bytes(data + b"xref\n0 %d\n0000000000 65535 f \n" % size + b"".join(offsets)
                 + b"trailer\n<< /Root 1 0 R /Size %d >>\nstartxref\n%d\n%%%%EOF\n" % (size, len(data)))
