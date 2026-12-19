"""Isolated, offline decoders for a bounded subset of HTML, XML and WordprocessingML."""

# Preload these codecs before the parser loses access to the filesystem.
import encodings.cp437
import encodings.utf_8_sig
import io
import json
import os
import re
import resource
import sys
from html.parser import HTMLParser
from xml.parsers import expat
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

WORD = "http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
TYPES = "http://schemas.openxmlformats.org/package/2006/content-types}"
MAIN = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
BLOCKS = {"p": "paragraph", "para": "paragraph", "paragraph": "paragraph", "li": "item",
          "th": "column", "td": "cell", "caption": "caption", "figcaption": "caption",
          "footnote": "footnote", "reference": "reference"}
HIDDEN = {"script", "style", "template", "head", "noscript", "iframe", "object", "svg"}
VOID = set("area base br col embed hr img input link meta param source track wbr".split())


def reject(*args):
    raise ValueError("Unsupported structure")


class Collector:
    def __init__(self, flavor):
        self.flavor = flavor
        self.stack = []
        self.indices = [0]
        self.ignored = 0
        self.omissions = 0
        self.elements = 0
        self.blocks = []
        self.active = None
        self.parts = []

    def start(self, name, attrs):
        self.elements += 1
        if len(self.stack) >= 64 or self.elements > 60000:
            reject()
        self.stack.append(name)
        self.indices[-1] += 1
        self.indices.append(0)
        if self.ignored:
            return
        if self.flavor == "docx":
            if len(self.stack) == 1 and name != WORD + "document":
                reject()
            if name in (WORD + t for t in ("del", "ins", "moveFrom", "moveTo", "altChunk",
                                           "vanish", "fldSimple", "instrText", "fldChar")):
                reject()
            if name in (WORD + "drawing", WORD + "pict", WORD + "object"):
                self.omit()
            elif name == WORD + "p":
                if WORD + "body" not in self.stack:
                    reject()
                self.begin("cell" if WORD + "tc" in self.stack else "paragraph")
            elif name == WORD + "pStyle" and self.active and self.active["kind"] == "paragraph":
                m = re.fullmatch(r"Heading([1-9])", attrs.get(WORD + "val", ""), re.I)
                if m:
                    self.active.update(kind="heading", level=int(m[1]))
            elif name in (WORD + "tab", WORD + "br", WORD + "cr") and self.active:
                self.parts.append("\t" if name == WORD + "tab" else "\n")
            return
        local = name.rsplit("}", 1)[-1].lower()
        if local in HIDDEN or (self.flavor == "html" and (
            "hidden" in attrs or attrs.get("aria-hidden") == "true"
        )):
            self.omit()
        elif local in BLOCKS:
            self.begin(BLOCKS[local])
        elif re.fullmatch(r"h[1-6]", local):
            self.begin("heading", int(local[1]))
        elif self.flavor == "xml" and local in ("title", "heading"):
            depth = sum(n.rsplit("}", 1)[-1] in ("section", "sec") for n in self.stack)
            self.begin("heading", depth + 1)
        elif local == "br" and self.active:
            self.parts.append("\n")
        elif local in ("img", "input", "embed"):
            self.omissions += 1

    def omit(self):
        self.ignored = len(self.stack)
        self.omissions += 1

    def begin(self, kind, level=0):
        if self.active or level > 9:
            reject()
        self.active = dict(kind=kind, path=self.indices[:-1], level=level)
        self.parts = []

    def data(self, text):
        if self.ignored:
            return
        if self.flavor == "docx" and (not self.stack or self.stack[-1] != WORD + "t"):
            return
        if self.active:
            self.parts.append(text)
        elif text.strip():
            reject()

    def end(self, name):
        if not self.stack or self.stack[-1] != name:
            reject()
        if self.ignored == len(self.stack):
            self.ignored = 0
        if self.active and len(self.stack) == len(self.active["path"]):
            text = "".join(self.parts)
            if text.strip():
                if len(self.blocks) >= 4096 or len(text) > 65536 or "\ufffd" in text:
                    reject()
                self.blocks.append(dict(self.active, text=text))
            self.active = None
            self.parts = []
        self.stack.pop()
        self.indices.pop()


class Html(HTMLParser):
    def __init__(self, sink):
        super().__init__(convert_charrefs=True)
        self.sink = sink

    def handle_starttag(self, tag, attrs):
        self.sink.start(tag, dict(attrs))
        if tag in VOID:
            self.sink.end(tag)

    def handle_startendtag(self, tag, attrs):
        self.sink.start(tag, dict(attrs))
        self.sink.end(tag)

    def handle_endtag(self, tag):
        self.sink.end(tag)

    def handle_data(self, text):
        self.sink.data(text)

    def handle_decl(self, decl):
        if decl.casefold() != "doctype html":
            reject()

    handle_pi = staticmethod(reject)
    unknown_decl = staticmethod(reject)


def xml(raw, start, end=None, data=None):
    parser = expat.ParserCreate(encoding="UTF-8", namespace_separator="}")
    parser.StartDoctypeDeclHandler = reject
    parser.ExternalEntityRefHandler = reject
    parser.EntityDeclHandler = reject
    parser.ProcessingInstructionHandler = reject
    parser.XmlDeclHandler = lambda v, enc, s: reject() if enc and enc.lower() != "utf-8" else None
    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = data
    parser.Parse(raw, True)


def main_part(raw, sink):
    with ZipFile(io.BytesIO(raw)) as doc:
        files = doc.infolist()
        if len(files) > 256 or sum(f.file_size for f in files) > 16 * 1024**2:
            reject()
        names = set()
        for f in files:
            n = f.filename
            if (n.casefold() in names or n != f.orig_filename or n.startswith("/") or "\\" in n
                    or ".." in n.split("/") or n.lower().endswith((".bin", ".exe"))
                    or f.compress_type not in (ZIP_STORED, ZIP_DEFLATED) or f.flag_bits & 1):
                reject()
            names.add(n.casefold())
        if (doc.getinfo("word/document.xml").file_size > 4 * 1024**2
                or doc.getinfo("[Content_Types].xml").file_size > 128 * 1024):
            reject()
        types = []

        def content_type(name, attrs):
            if name == TYPES + "Override" and attrs.get("PartName") == "/word/document.xml":
                types.append(attrs.get("ContentType"))

        xml(doc.read("[Content_Types].xml"), content_type)
        if types != [MAIN]:
            reject()
        # No link traversal, relationship resolution or ZIP extraction to disk.
        sink.omissions += sum(n.startswith(("word/header", "word/footer", "word/footnotes",
                                            "word/endnotes", "word/comments")) for n in names)
        return doc.read("word/document.xml")


def run():
    for kind, value in ((resource.RLIMIT_AS, 256 * 1024**2), (resource.RLIMIT_CPU, 4),
                        (resource.RLIMIT_CORE, 0), (resource.RLIMIT_FSIZE, 8 * 1024**2)):
        resource.setrlimit(kind, (value, value))
    # Only the checked-out application directory is added to the isolated import path.
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from pdf_worker import _restrict
    flavor = sys.argv[1]
    sink = Collector(flavor)
    version = f"python/{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    if flavor != "html":
        version += " " + expat.EXPAT_VERSION
    _restrict()
    raw = sys.stdin.buffer.read(4 * 1024**2 + 1)
    if not 0 < len(raw) <= 4 * 1024**2:
        reject()
    if flavor == "html":
        parser = Html(sink)
        text = raw.decode("utf-8-sig")
        if "\x00" in text or "\ufffd" in text:
            reject()
        parser.feed(text)
        parser.close()
    else:
        if flavor == "docx":
            raw = main_part(raw, sink)
        xml(raw, sink.start, sink.end, sink.data)
    if sink.stack or not sink.blocks:
        reject()
    payload = dict(revision_id=sys.argv[2], format=flavor, engine=version, blocks=sink.blocks, omitted_subtrees=sink.omissions)
    sys.stdout.buffer.write(json.dumps(payload, ensure_ascii=False).encode("utf-8"))


if __name__ == "__main__":
    try:
        run()
    except Exception:
        sys.exit(1)
