"""Operator-directed intake. A document can never choose a source, path or credential."""

import os
import re
import socket
import ssl
import stat
from contextlib import contextmanager
from dataclasses import dataclass
from http.client import HTTPException, HTTPSConnection
from io import BytesIO
from ipaddress import ip_address
from pathlib import Path
from typing import BinaryIO, Callable
from urllib.parse import urlsplit
from uuid import UUID

import psycopg
from botocore.exceptions import BotoCoreError, ClientError

from core.knowledge_model.source import OriginalContent, Permission, SourceRevision, require_english
from core.source_traceability.archive import OriginalStore, SourceAccessDenied
from infrastructure.pdf_batch import BatchItem, Outcome, Status, _bounded, import_batch
from infrastructure.pdf_import import _import_checked
from infrastructure.pdf_parser import PdfLimits
from infrastructure.postgresql.services import Service, ServiceDatabase


@dataclass(frozen=True)
class Target:
    citation_id: UUID
    revision_id: UUID

    def __post_init__(self):
        if not isinstance(self.revision_id, UUID) or not isinstance(self.citation_id, UUID):
            raise ValueError("Expected a citation and a revision ID")


def upload(database: ServiceDatabase, originals: OriginalStore, target: Target,
           stream: BinaryIO, *, limits=PdfLimits()) -> Status:
    """One bounded manual upload. The transport owns the stream and its name is ignored."""
    @contextmanager
    def opened():
        yield stream

    item = BatchItem(target.citation_id, target.revision_id, opened)
    return import_batch(database, originals, [item], limits=limits)[0].status


def _local(directory_fd, revision):
    name = str(revision.id) + ".pdf"
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory_fd)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            raise ValueError("Expected a single regular file")
        raw = stream.read(revision.original.byte_count + 1)
        after = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
                after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise OSError("File changed during the read")
        return raw


@dataclass(frozen=True)
class Publisher:
    """One explicitly approved monitoring URL and public IPv4 address. Never use discovery URLs."""
    url: str
    address: str

    def __post_init__(self):
        parts = urlsplit(self.url)
        ip = ip_address(self.address)
        if (parts.scheme != "https" or not parts.hostname or parts.netloc != parts.hostname
                or not re.fullmatch("[a-z0-9.-]+", parts.hostname)
                or parts.query or parts.fragment or not parts.path.startswith("/")
                or parts.path.startswith("//") or not self.url.isascii()
                or not self.url.isprintable() or " " in self.url or "\\" in self.url
                or ip.version != 4 or not ip.is_global or ip.is_multicast or ip.is_reserved):
            raise ValueError("Use an exact HTTPS publication path and a fixed public IPv4 address")

    def read(self, revision: SourceRevision):
        if self.url != revision.source_url:
            raise SourceAccessDenied("Publication URL does not match the active grant")
        parts = urlsplit(self.url)
        connection = _Pinned(parts.hostname, self.address)
        try:
            connection.request("GET", parts.path, headers={"Accept": "application/pdf",
                                                          "Accept-Encoding": "identity"})
            response = connection.getresponse()
            if response.status in (404, 410):
                raise FileNotFoundError("Remote publication absent")
            if response.status != 200:
                raise OSError("Unexpected HTTP status")
            if (response.headers.get_content_type() != "application/pdf"
                    or response.getheader("Content-Encoding", "identity").lower() != "identity"):
                raise ValueError("Unexpected media type or encoding")
            raw = response.read(revision.original.byte_count + 1)
            length = response.getheader("Content-Length")
            if length is not None and int(length) != len(raw) and len(raw) <= revision.original.byte_count:
                raise OSError("Incomplete publication response")
            return raw
        finally:
            connection.close()


class _Pinned(HTTPSConnection):
    def __init__(self, hostname, address):
        super().__init__(hostname, port=443, timeout=15, context=ssl.create_default_context())
        self.address = address

    def connect(self):
        raw = socket.create_connection((self.address, self.port), self.timeout)
        try:
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


def _check(db, originals, target, load, limits):
    row = db.execute(
        "SELECT revision::text, citation_id, layout IS NOT NULL FROM esku.source_pdf(%s)",
        (target.revision_id,),
    ).fetchone()
    if not row or row[1] != target.citation_id:
        raise SourceAccessDenied("Missing active source permit")
    revision = SourceRevision.model_validate_json(row[0])
    require_english(revision.language)
    if (revision.id != target.revision_id or revision.media_type != "application/pdf"
            or revision.rights.collection != Permission.ALLOWED or not revision.rights.basis
            or not 0 < revision.original.byte_count <= limits.size):
        raise SourceAccessDenied("Invalid source permit")
    raw = load(revision)
    if OriginalContent.from_bytes(raw) != revision.original:
        return Status.CHANGED if row[2] else Status.INVALID
    if row[2]:
        return Status.UNCHANGED
    _import_checked(db, originals, revision.id, lambda: BytesIO(raw), limits,
                    batch_citation=target.citation_id)
    return Status.IMPORTED


def _poll(database, originals, targets, load: Callable[[SourceRevision], bytes], limits):
    plan = _bounded(targets)
    if not all(isinstance(t, Target) for t in plan):
        raise ValueError("Expected a list of targets")
    seen = set()
    results = []
    with database.connect(Service.SOURCE) as db:
        for i, target in enumerate(plan):
            if target in seen:
                status = Status.DUPLICATE
            else:
                try:
                    with db.transaction():
                        status = _check(db, originals, target, load, limits)
                except SourceAccessDenied:
                    status = Status.WITHHELD
                except FileNotFoundError:
                    status = Status.MISSING
                except ValueError:
                    status = Status.INVALID
                except (OSError, HTTPException, ClientError, BotoCoreError):
                    status = Status.UNAVAILABLE
                except psycopg.Error:
                    if db.closed or db.broken:
                        raise
                    status = Status.DATABASE_ERROR
            results.append(Outcome(i, target.citation_id, target.revision_id, status))
            seen.add(target)
    return tuple(results)


def poll_directory(database, originals, directory: Path, targets, *, limits=PdfLimits()):
    """One sweep of the configured revision filenames. Ignore all unrelated files."""
    directory_fd = os.open(directory, os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY)
    try:
        return _poll(database, originals, targets, lambda r: _local(directory_fd, r), limits)
    finally:
        os.close(directory_fd)


def poll_publication(database, originals, target: Target, publisher: Publisher, *, limits=PdfLimits()):
    """One authorized probe. A changed body needs independent review and a new permit."""
    return _poll(database, originals, (target,), publisher.read, limits)[0].status
