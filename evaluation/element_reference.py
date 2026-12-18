"""Independent, local example documents with exact expected text and element positions."""

from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from core.knowledge_model.markup import DOCX

HTML = """<!doctype html><html><head><title>Metadata</title></head><body>
<h1>Arşiv</h1><h2>Yönetim</h2><p>Bağlı  <strong>kayıt &amp; kanıt.</strong></p>
<script>ignore</script><p hidden>hidden</p><table><tr><td>10 gün</td></tr></table>
</body></html>""".encode()
XML = """<?xml version="1.0" encoding="UTF-8"?>
<doc xmlns="urn:example"><title>Arşiv</title><section>
<title>Yönetim</title><para>Bağlı  <b>kayıt &amp; kanıt.</b></para>
<table><tr><td>10 gün</td></tr></table></section></doc>""".encode()
TYPES = """<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml"
ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""
RELS = """<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Target="word/document.xml"
Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"/>
</Relationships>"""
MAIN = """<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>
<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Arşiv</w:t></w:r></w:p>
<w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr><w:r><w:t>Yönetim</w:t></w:r></w:p>
<w:p><w:r><w:t xml:space="preserve">Bağlı  </w:t></w:r>
<w:r><w:rPr><w:b/></w:rPr><w:t>kayıt &amp; kanıt.</w:t></w:r></w:p>
<w:tbl><w:tr><w:tc><w:p><w:r><w:t>10 gün</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
</w:body></w:document>"""


def package(body=MAIN, **extra):
    out = BytesIO()
    parts = {"[Content_Types].xml": TYPES, "_rels/.rels": RELS, "word/document.xml": body, **extra}
    with ZipFile(out, "w") as archive:
        for name, text in parts.items():
            archive.writestr(ZipInfo(name), text, compress_type=ZIP_DEFLATED)
    return out.getvalue()


FORMATS = {
    "text/html": (HTML, ((1, 2, 1), (1, 2, 2), (1, 2, 3), (1, 2, 6, 1, 1))),
    "application/xml": (XML, ((1, 1), (1, 2, 1), (1, 2, 2), (1, 2, 3, 1, 1))),
    DOCX: (package(), ((1, 1, 1), (1, 1, 2), (1, 1, 3), (1, 1, 4, 1, 1, 1))),
}
TEXT = ("Arşiv", "Yönetim", "Bağlı  kayıt & kanıt.", "10 gün")
