"""IAEA English file identity and copy flags. This record cannot grant any rights."""

import hashlib
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field

from core.knowledge_model.source import OriginalContent, SourceIntegrityError
from infrastructure.iaea_hierarchy import DIRECTORY, Fixed, hierarchy

FILE_DIGEST = "8c8458ae76771d49553c2a1d185402cb5dad6e65b4348763bf36cd384223874d"
FILES = DIRECTORY / "english-files.jsonl"
RIGHTS_URL = "https://www.iaea.org/publications/rights-and-permissions"


class EnglishFile(Fixed):
    code: str
    isbn: str
    year: int
    language: Literal["en"]
    url: str
    sha256: str = Field(pattern="^[0-9a-f]{64}$")
    byte_count: int = Field(gt=0, le=32 * 1024**2)
    pages: int = Field(gt=0, le=512)
    copy_allowed: bool
    encrypted: bool

    @property
    def original(self) -> OriginalContent:
        return OriginalContent(sha256=self.sha256, byte_count=self.byte_count)


@lru_cache(maxsize=1)
def reviewed_files(path: Path = FILES) -> tuple[EnglishFile, ...]:
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != FILE_DIGEST:
        raise SourceIntegrityError("Unreviewed file register")
    rows = tuple(EnglishFile.model_validate_json(line) for line in data.splitlines())
    catalogue = hierarchy()
    expected = [r for r in catalogue if r.level in (
        "safety_fundamentals", "requirements", "security_fundamentals", "recommendations",
    )]
    # Append each wave in register order. Do not renumber archived file slots.
    safety = [r for r in catalogue if r.level == "safety_guides"]
    security = [r for r in catalogue if r.level == "implementing_guides"]
    expected.extend(safety[:5] + security[:2])
    for offset in range(2):
        expected.extend((safety[5 + offset], security[2 + offset]))
    if len(rows) != len(expected) or len({r.sha256 for r in rows}) != len(rows):
        raise SourceIntegrityError("Incomplete or duplicate PDF identity")
    for r, p in zip(rows, expected, strict=True):
        if (r.code, r.year, r.isbn, r.url) != (p.code, p.year, p.isbn, p.links["en"]):
            raise SourceIntegrityError("Edition does not match the reviewed English collection")
    return rows


def match_file(original: OriginalContent) -> EnglishFile | None:
    return next((r for r in reviewed_files() if r.original == original), None)


def local_status(directory: Path | None = None) -> dict:
    """Read file identity only. Never open a login, register a grant or follow a URL."""
    result = []
    for number, entry in enumerate(reviewed_files(), 1):
        row = {"code": entry.code, "year": entry.year, "language": entry.language,
               "filename": f"{number:02d}.pdf", "pages": entry.pages, "source_url": entry.url,
               "sha256": entry.sha256, "bytes": entry.byte_count,
               "file_policy": "copy_enabled" if entry.copy_allowed else "view_only",
               "verification": "not_checked"}
        if directory is not None:
            file = directory / row["filename"]
            if file.is_symlink() or not file.is_file():
                row["verification"] = "missing_or_unsafe"
            else:
                with file.open("rb") as stream:
                    bounded = stream.read(entry.byte_count + 1)
                row["verification"] = ("matched" if OriginalContent.from_bytes(bounded) == entry.original
                                       else "changed")
        result.append(row)
    return {"basis": RIGHTS_URL, "scope": "personal_local_reference",
            "ai_processing": "withheld", "external_model": "withheld", "redistribution": "withheld",
            "files": result}


def main() -> None:
    import argparse
    import json
    parser = argparse.ArgumentParser(description="Check personal English copies against the reviewed register")
    parser.add_argument("--directory", type=Path, help="Private, trusted directory with the numbered PDFs")
    args = parser.parse_args()
    print(json.dumps(local_status(args.directory), indent=2))


if __name__ == "__main__":
    main()
