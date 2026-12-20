import json
import os
import socket
import ssl
import subprocess
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import BytesIO
from pathlib import Path
from threading import Thread
from uuid import uuid4

import psycopg
import pytest
from semantic_fixture import training
from test_pdf_batch import approve, citation, document

from core.knowledge_model.source import OriginalContent
from evaluation import semantic_reference as ref
from infrastructure.bge import FILES, digest
from infrastructure.object_storage.s3 import S3OriginalStore
from infrastructure.pdf_batch import Status
from infrastructure.pdf_import import withdraw_pdf
from infrastructure.pdf_intake import Publisher, Target, poll_directory, poll_publication, upload
from infrastructure.postgresql.services import Service
from infrastructure.publications import register
from infrastructure.workload import TOKENIZER, prepare

native = pytest.mark.skipif(not os.environ.get("ESKU_PDF_PYTHON"), reason="Set ESKU_PDF_PYTHON")


@pytest.fixture
def inbox(source_database, service_factory, s3, create_bucket):
    owner, writer = service_factory(Service.SOURCE)
    originals = S3OriginalStore(s3, create_bucket(versioned=True))
    with psycopg.connect(source_database, autocommit=True) as db:
        rows = [citation(i) for i in (1, 2, 3)]
        register(db, tuple(rows))
        targets = [Target(row.id, approve(db, owner, row, document(i)).id)
                   for i, row in enumerate(rows, 1)]
        yield db, writer, originals, targets


@native
def test_upload_and_directory_restart_change_missing_duplicate_and_withdrawal(
        inbox, service_factory, tmp_path, monkeypatch):
    db, writer, store, (a, b, c) = inbox
    _, stranger = service_factory(Service.SOURCE)
    buf = BytesIO(document(1))
    assert upload(stranger, store, a, buf) == Status.WITHHELD
    assert upload(writer, store, Target(uuid4(), a.revision_id), buf) == Status.WITHHELD
    assert buf.tell() == 0
    assert upload(writer, store, a, buf) == Status.IMPORTED
    assert not buf.closed
    buf.seek(0)
    assert upload(writer, store, a, buf) == Status.ALREADY_IMPORTED
    assert buf.tell() == 0
    path = tmp_path / f"{b.revision_id}.pdf"
    path.write_bytes(document(2))
    (tmp_path / "unlisted.pdf").write_bytes(b"never import")
    def scan():
        return [o.status for o in poll_directory(writer, store, tmp_path, [b, b, c])]
    assert scan() == [Status.IMPORTED, Status.DUPLICATE, Status.MISSING]
    second = tmp_path / f"{c.revision_id}.pdf"
    second.write_bytes(document(3))
    assert scan() == [Status.UNCHANGED, Status.DUPLICATE, Status.IMPORTED]
    path.write_bytes(document(7))
    assert scan() == [Status.CHANGED, Status.DUPLICATE, Status.UNCHANGED]
    assert store.get(OriginalContent.from_bytes(document(2))) == document(2)
    path.unlink()
    assert scan()[0] == Status.MISSING
    path.symlink_to(second)
    assert scan()[0] == Status.UNAVAILABLE
    path.unlink()
    os.link(second, path)
    assert scan() == [Status.INVALID, Status.DUPLICATE, Status.INVALID]
    path.unlink()
    assert withdraw_pdf(db, b.revision_id)
    assert withdraw_pdf(db, c.revision_id)
    monkeypatch.setattr("infrastructure.pdf_intake._local", lambda *_: pytest.fail("Opened after withdrawal"))
    assert scan() == [Status.WITHHELD, Status.DUPLICATE, Status.WITHHELD]
    assert db.execute("SELECT count(*) FROM esku.outbox_event").fetchone() == (3,)


def test_endpoint_configuration_rejects_redirectable_or_private_destinations():
    for value in ("127.0.0.1", "0.0.0.0", "169.254.169.254", "192.168.1.2", "10.2.3.4",
                  "224.1.2.3", "198.51.100.1", "::1"):
        with pytest.raises(ValueError):
            Publisher("https://example.test/3.pdf", value)
    for url in ("http://example.test/3.pdf", "https://bad@example.test/3.pdf", "https://a/3?u=url",
                "https://example.test:80/3.pdf", "https://example.test//3", "https://example.test/3#x"):
        with pytest.raises(ValueError):
            Publisher(url, "8.8.8.8")


@pytest.fixture
def tls_origin(tmp_path, monkeypatch):
    # All sockets terminate on this disposable test server. No external network is used.
    cert, key = tmp_path / "cert.pem", tmp_path / "key.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                    "-subj", "/CN=example.test", "-addext", "subjectAltName=DNS:example.test",
                    "-keyout", str(key), "-out", str(cert)], capture_output=True, check=True)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert, key)
    state = {"status": 200, "payload": document(1), "calls": [], "type": "application/pdf"}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            state["calls"].append((self.path, self.headers["Host"]))
            self.send_response(state["status"])
            self.send_header("Location", "https://example.test/disallowed")
            self.send_header("Content-Type", state["type"])
            self.send_header("Content-Length", str(len(state["payload"])))
            self.end_headers()
            self.wfile.write(state["payload"])

        def log_message(self, *args):
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        server.socket = ctx.wrap_socket(server.socket, server_side=True)
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        connect = socket.create_connection

        def local(address, timeout, *args, **kwargs):
            if address == ("8.8.8.8", 443):
                return connect(server.server_address, timeout)
            if address[0] not in ("127.0.0.1", "localhost"):
                pytest.fail("Unexpected destination")
            return connect(address, timeout, *args, **kwargs)

        monkeypatch.setattr(socket, "create_connection", local)
        monkeypatch.setenv("SSL_CERT_FILE", str(cert))
        try:
            yield state
        finally:
            server.shutdown()
            worker.join(timeout=3)


@native
def test_https_permit_before_fetch_and_retained_original(inbox, tls_origin, service_factory):
    db, writer, store, (target, _, _) = inbox
    _, other = service_factory(Service.SOURCE)
    monitor = Publisher("https://example.test/1.pdf", "8.8.8.8")
    wrong = Publisher("https://example.test/2.pdf", "8.8.8.8")
    def poll():
        return poll_publication(writer, store, target, monitor)
    assert poll_publication(other, store, target, monitor) == Status.WITHHELD
    assert poll_publication(writer, store, target, wrong) == Status.WITHHELD
    assert not tls_origin["calls"]
    assert poll() == Status.IMPORTED
    assert poll() == Status.UNCHANGED
    tls_origin.update(payload=document(2))
    assert poll() == Status.CHANGED
    tls_origin.update(status=302)
    assert poll() == Status.UNAVAILABLE
    tls_origin.update(status=200, type="text/html")
    assert poll() == Status.INVALID
    tls_origin.update(status=410)
    assert poll() == Status.MISSING
    assert withdraw_pdf(db, target.revision_id)
    assert poll() == Status.WITHHELD
    assert tls_origin["calls"] == [("/1.pdf", "example.test")] * 6
    assert store.get(OriginalContent.from_bytes(document(1))) == document(1)
    assert db.execute("SELECT count(*) FROM esku.source_revision").fetchone() == (1,)


@native
def test_private_preflight_gates_long_inputs_and_abstains_without_access(
        source_database, service_factory, s3, create_bucket, monkeypatch):
    reference = json.loads((Path(__file__).resolve().parents[1] / "evaluation/workload_v1.json").read_text())
    assert reference.pop("fingerprint") == digest(reference)
    assert reference["vocabulary_sha256"] == FILES[TOKENIZER]
    assert reference["measured_tokens"] == 248
    assert reference["rows"][0]["sha256"] == ref.ORIGINAL.sha256
    lengths = reference["rows"][0]["lengths"]
    assert len(lengths) == 18 and sum(i["tokens"] for i in lengths) == 248

    class LongInput:
        fingerprint = "test-only"

        def __call__(self, text):
            return 513 if "obsolete copies" in text else 12

    with training(source_database, service_factory, s3, create_bucket) as ctx:
        db, reader, store, revision, _ = ctx
        report = prepare(reader, store, [revision, revision], LongInput())
        assert report["counts"] == {"review": 1} and report["repeated_requests"] == 1
        assert report["rows"][0]["outside_profile"] == 1
        assert "obsolete copies" not in json.dumps(report)
        assert [r["block"] for r in report["rows"][0]["lengths"]] == [r["block"] for r in lengths]
        assert withdraw_pdf(db, revision)
        monkeypatch.setattr(store, "get", lambda *_: pytest.fail("Read after withdrawal"))
        withheld = prepare(reader, store, [revision], LongInput())
        assert withheld["counts"] == {"withheld": 1} and withheld["measured_tokens"] == 0
        assert withheld["rows"] == [{"revision": str(revision), "state": "withheld"}]
