"""An original, English training publication. The answer file is separate."""

import hashlib
import textwrap
from pathlib import Path

from core.knowledge_model.bibliography import Citation
from core.knowledge_model.source import OriginalContent, Permission, SourceDocument, SourceRights
from evaluation.layout_reference import Line, make_document

VERSION = "nroks-cases/1"
DOCUMENT = SourceDocument(key="example.test:nroks-practice-cases")
CITATION = Citation(
    code="NROKS-EN-01", title="Engineering and management scenarios", series="NROKS test materials",
    publisher="NROKS", year=2026, isbn="9780000000033", source_url="https://example.test/nroks-cases.pdf")
RIGHTS = SourceRights(collection=Permission.ALLOWED, ai_processing=Permission.ALLOWED,
                      redistribution=Permission.ALLOWED, basis="Original English NROKS evaluation material.")
SOURCE = Path(__file__).with_name("paragraphs_en_v1.txt").read_bytes()
if hashlib.sha256(SOURCE).hexdigest() != "391b8069c279862ff98f2d715c6ba867b85672021df777789f3173eead610ad4":
    raise ValueError("Version the source before changing an input paragraph")
TEXTS = {f"{i // 4 + 1}.{i % 4 + 1}": s for i, s in enumerate(SOURCE.decode("ascii").splitlines())}


def document():
    pages = []
    for p in range(1, 15):
        lines = [Line("head", 44, 391, "NROKS   /   Engineering and management scenarios", 16)]
        for i in range(1, 5):
            key = f"{p}.{i}"
            pieces = textwrap.wrap(f"{key}. {TEXTS[key]}", width=80, break_long_words=False, break_on_hyphens=False)
            if len(pieces) > 4:
                raise ValueError("Paragraph longer than one slot")
            lines.extend(Line(key, 44, 341-80*(i-1)-16*n, s) for n, s in enumerate(pieces))
        lines.append(Line("foot", 44, 22, f"Original NROKS test material     /     Page {p} of 14", 9))
        pages.append(tuple(lines))
    return make_document(tuple(pages))


PDF = document()
ORIGINAL = OriginalContent.from_bytes(PDF)
