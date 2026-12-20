"""Original English PDFs for the transfer experiment. No evaluation labels here."""

import hashlib
import json
import textwrap
from pathlib import Path
from types import SimpleNamespace

from core.knowledge_model.bibliography import Citation
from core.knowledge_model.source import OriginalContent, SourceDocument
from evaluation.layout_reference import Line, make_document
from evaluation.paragraph_source import RIGHTS

BODY_HASH = "2ce8cc3d4ce896536fca574bd6b35b3ed80ef45cac4d187ce175addd73f872ec"
DATA = Path(__file__).with_name("cross_document_bodies_v1.json").read_bytes()
if hashlib.sha256(DATA).hexdigest() != BODY_HASH:
    raise ValueError("Changed transfer paragraphs")
BODIES = json.loads(DATA)
TITLES = {"A": "Planning notes", "B": "Field observations", "C": "Review findings"}


def publication(code):
    index = list(TITLES).index(code)
    texts = {k.split("/")[1]: s for k, s in BODIES.items() if k.startswith(code + "/")}
    pages = []
    for p in range(1, 8):
        lines = [Line("head", 44, 391, "NROKS   /   " + TITLES[code], 16)]
        for j in range(1, 5):
            number = f"{p}.{j}"
            words = textwrap.wrap(number + ". " + texts[number], width=80, break_on_hyphens=False,
                                  break_long_words=False)
            if len(words) > 4:
                raise ValueError("Text exceeds the reserved space")
            lines.extend(Line(number, 44, 341 - 80*(j-1) - 16*k, line) for k, line in enumerate(words))
        lines.append(Line("foot", 44, 22, f"Original NROKS test material     /     {code}     /     Page {p} of 7", 9))
        pages.append(tuple(lines))
    pdf = make_document(tuple(pages))
    citation = Citation(
        code=f"NROKS-XD-{code}", title=TITLES[code], series="NROKS test materials", year=2026,
        publisher="NROKS", isbn=("9780000000040", "9780000000057", "9780000000064")[index],
        source_url=f"https://example.test/nroks-xd-{code}.pdf")
    return SimpleNamespace(PDF=pdf, TEXTS=texts, ORIGINAL=OriginalContent.from_bytes(pdf), RIGHTS=RIGHTS,
                           DOCUMENT=SourceDocument(key="example.test:xd-" + code.lower()),
                           VERSION="nroks-xd/1", CITATION=citation)
