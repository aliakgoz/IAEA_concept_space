"""Run the native PDF parser out of process with a bounded input and output."""

import os
import re
import subprocess
from dataclasses import dataclass, fields
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile

from core.knowledge_model.pdf import PdfText
from core.knowledge_model.source import SourceIntegrityError


@dataclass(frozen=True)
class PdfLimits:
    size: int = 32 * 1024 * 1024
    pages: int = 512
    lines: int = 30000
    output: int = 12 * 1024 * 1024
    timeout: int = 35

    def __post_init__(self) -> None:
        for limit in fields(self):
            value = getattr(self, limit.name)
            if type(value) is not int or not 1 <= value <= limit.default:
                raise ValueError("PDF limits may only be reduced")


_ERRORS = {
    10: "PDF size limit", 11: "PDF page limit", 12: "Unsupported PDF coordinates",
    13: "PDF line limit", 14: "No native text. Check whether OCR is needed",
    15: "PDF result limit", 16: "PDF reader failed",
}


def _check_envelope(raw: bytes, limits: PdfLimits) -> None:
    if not 0 < len(raw) <= limits.size:
        raise SourceIntegrityError("PDF size limit")
    if not re.match(rb"%PDF-[12]\.[0-9][\r\n]", raw) or b"/Encrypt" in raw:
        raise SourceIntegrityError("Unsupported PDF header or encryption")
    end = re.search(rb"startxref\s+([0-9]{1,10})\s+%%EOF\s*\Z", raw[-1024:])
    if end is None:
        raise SourceIntegrityError("Invalid PDF trailer")
    location = int(end[1])
    if not re.match(rb"(?:xref\s|[0-9]+\s+[0-9]+\s+obj\b)", raw[location:location+80]):
        raise SourceIntegrityError("Invalid PDF cross-reference")


def parse_pdf(raw: bytes, limits: PdfLimits = PdfLimits()) -> PdfText:
    _check_envelope(raw, limits)
    executable = os.environ.get("ESKU_PDF_PYTHON", "")
    if not os.path.isabs(executable) or not os.access(executable, os.X_OK):
        raise RuntimeError("Set ESKU_PDF_PYTHON to the absolute path of the PDF interpreter")
    arguments = [
        executable, "-I", "-B", str(Path(__file__).resolve().with_name("pdf_worker.py")),
        str(limits.size), str(limits.pages), str(limits.lines), str(768 * 1024**2),
        "25", str(limits.output),
    ]
    with TemporaryDirectory() as directory, TemporaryFile(dir=directory) as output:
        try:
            result = subprocess.run(
                arguments, input=raw, cwd=directory, stdout=output, stderr=subprocess.DEVNULL,
                env={"LANG": "C.UTF-8", "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"},
                timeout=limits.timeout, close_fds=True, check=False,
            )
        except subprocess.TimeoutExpired:
            raise SourceIntegrityError("PDF reader timed out") from None
        if result.returncode:
            raise SourceIntegrityError(_ERRORS.get(result.returncode, "PDF reader stopped"))
        output.seek(0)
        payload = output.read(limits.output + 1)
    try:
        if len(payload) <= limits.output:
            parsed = PdfText.model_validate_json(payload)
            if ((parsed.parser, parsed.version, parsed.core_version, parsed.ocr)
                    == ("docling-parse", "7.29.1", "2.110.0", False)
                    and len(parsed.pages) <= limits.pages
                    and parsed.quality().text_lines <= limits.lines):
                return parsed
    except (ValueError, RecursionError):
        pass
    raise SourceIntegrityError("Invalid or unsupported PDF reader output")
