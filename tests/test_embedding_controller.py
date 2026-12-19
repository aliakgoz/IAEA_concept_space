"""Fault and authorization tests. Use a unit-vector transport probe, never publisher text."""

import json
import os
import socket
import struct
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from psycopg import errors
from pydantic import ValidationError
from semantic_fixture import rebind, restore_training, training

from core.knowledge_model.execution import ExecutionCost, ExecutionOutcome, ModelExecution, TokenUsage
from core.knowledge_model.source import SourceIntegrityError
from core.source_traceability.archive import SourceAccessDenied
from infrastructure.bge import FILES, MODELS, VERSION, Representation, digest
from infrastructure.embedding_checkpoint import EmbeddingShards
from infrastructure.embedding_controller import Limits, Window, _control
from infrastructure.embedding_format import decode, serialize
from infrastructure.local_encoder import LocalEncoder, check_execution
from infrastructure.model_worker import MAX_REQUEST, receive, request, send
from infrastructure.pdf_import import withdraw_pdf
from infrastructure.postgresql.services import Service
from infrastructure.workload import TOKENIZER


class Count:
    fingerprint = FILES[TOKENIZER]

    def __call__(self, text):
        return 4


class Probe:
    """Synthetic storage protocol. The optional --replace-worker run measures real inference."""
    device = "cpu"
    version = digest([VERSION, device])
    code = digest("protocol probe")

    def __init__(self):
        self.deadline = time.monotonic()+180
        self.tickets = []

    def compute(self, ticket, texts, deadline):
        assert ticket not in self.tickets and time.monotonic() < deadline <= self.deadline
        self.tickets.append(ticket)
        now = datetime.now(UTC)
        n = 4*len(texts)
        event = ModelExecution(
            key="test-only/" + str(ticket), provider="local/cpu",
            model_name=MODELS["encoder"][0], model_version=MODELS["encoder"][1],
            configuration_version=self.version, started_at=now, recorded_at=now,
            finished_at=now, outcome=ExecutionOutcome.SUCCEEDED, input_refs=(digest(texts),),
            output_refs=(digest(["probe", texts]),), tokens=TokenUsage(
                input_tokens=n, output_tokens=0, total_tokens=n),
            cost=ExecutionCost(amount=Decimal(0), currency="USD"))
        unit = np.zeros(1024, dtype=np.float32)
        unit[7] = 1
        vector = Representation(self.version, unit, {5: 1.0}, np.stack([unit]*3))
        return event, [vector for _ in texts]


@pytest.fixture
def control(source_database, service_factory, s3, create_bucket):
    if not os.environ.get("ESKU_PDF_PYTHON"):
        pytest.skip("Set ESKU_PDF_PYTHON")
    with training(source_database, service_factory, s3, create_bucket) as ctx:
        admin, reader, source, revision, _ = ctx
        _, owner = service_factory(Service.CONTROLLER)
        data = SimpleNamespace(db=admin, reader=reader, owner=owner, source=source,
                               revision=revision, job=uuid4(), probe=Probe(),
                               store=EmbeddingShards(s3, create_bucket(versioned=True)))

        def run(*, n=4, rate=360000, expires=None, store=None, reader=None, **options):
            limits = dict(attempts=4, tokens=100, attempts_per_batch=2, batch_seconds=10,
                          max_rate=360000, overhead=2, cap=5000)
            window = Window(expires=expires or datetime.now(UTC)+timedelta(minutes=2),
                            idle_seconds=5, max_new=n, rate=rate)
            limits.update(options)
            return _control(owner, reader or data.reader, source, revision, store or data.store,
                            data.job, Limits(**limits), window, data.probe, Count())
        data.run = run
        yield data


def test_job_budget_across_stops_and_immutable_terms(control, service_factory):
    c = control
    paused = c.run(n=1, cap=2004)
    assert (paused.state, paused.confirmed, paused.attempts, paused.reserved_micros) == (
        "paused", 8, 1, 1002)
    with pytest.raises(SourceIntegrityError, match="pinned"):
        c.run(cap=10000)
    with pytest.raises(SourceIntegrityError, match="pinned"):
        c.run(cap=2004, batch_size=4)
    other_id, other = service_factory(Service.READER)
    from infrastructure.postgresql.source_repository import SourceRepository
    SourceRepository(c.db).grant_original_read(revision_id=c.revision, principal_id=other_id)
    with pytest.raises(SourceIntegrityError, match="pinned"):
        c.run(cap=2004, reader=other)
    state = c.run(cap=2004)
    assert (state.state, state.reused, state.computed, state.confirmed) == ("cost_limit", 8, 8, 16)
    again = c.run(cap=2004)
    assert again.state == "cost_limit" and again.issued_tokens == 64
    assert again.external_cost_micros == 0 and len(c.probe.tickets) == 2
    _, outsider = service_factory(Service.CONTROLLER)
    for user, count in ((c.owner, 2), (outsider, 0)):
        with user.connect(Service.CONTROLLER) as db:
            for table in ("embedding_receipt", "embedding_attempt"):
                assert db.execute(f"SELECT count(*) FROM esku.{table}").fetchone() == (count,)
                with pytest.raises(errors.InsufficientPrivilege):
                    db.execute(f"DELETE FROM esku.{table}")
            with pytest.raises(errors.InsufficientPrivilege):
                db.execute("SELECT * FROM esku.pdf_permit")
            with pytest.raises(errors.InsufficientPrivilege):
                db.execute("SELECT * FROM esku.source_revision")
    with c.reader.connect(Service.READER) as db:
        with pytest.raises(errors.InsufficientPrivilege):
            db.execute("SELECT * FROM esku.embedding_attempt")


def test_offline_caps_reject_before_inference(control):
    c = control
    for reason, opts in (
        ("price_limit", dict(rate=360001)),
        ("time_limit", dict(expires=datetime.now(UTC)-timedelta(seconds=1))),
        ("time_limit", dict(expires=datetime.now(UTC)+timedelta(seconds=3))),
        ("token_limit", dict(tokens=31)), ("attempt_limit", dict(attempts=0)),
        ("cost_limit", dict(cap=1001)), ("paused", dict(n=0)),
    ):
        c.job = uuid4()
        result = c.run(**opts)
        assert (result.state, result.confirmed, result.attempts) == (reason, 0, 0)
    assert c.probe.tickets == []
    for bad in (dict(attempts=True), dict(rate=-1), dict(tokens=1.2), dict(batch_size=0)):
        with pytest.raises(ValidationError):
            c.run(**bad)
    c.job = uuid4()
    # 10 seconds at one microdollar per hour still reserves one, plus the overhead.
    assert c.run(rate=1, n=1).reserved_micros == 3


def test_run_lost_acknowledgment_full_restore_and_audit(control, s3, monkeypatch):
    c = control
    save = s3.put_object

    def lost(**kwargs):
        save(**kwargs)
        raise ConnectionAbortedError("Missing reply")

    with monkeypatch.context() as patch:
        patch.setattr(s3, "put_object", lost)
        with pytest.raises(ConnectionAbortedError):
            c.run(attempts=3, tokens=72, cap=3006)
    assert c.db.execute("SELECT count(*) FROM esku.embedding_receipt").fetchone() == (0,)
    result = c.run(attempts=3, tokens=72, cap=3006)
    assert (result.state, result.reused, result.computed, result.attempts) == ("complete", 8, 10, 3)
    again = c.run(n=0, attempts=3, tokens=72, cap=3006)
    assert again.reused == 18 and again.computed == 0 and again.confirmed == 18
    assert len(c.probe.tickets) == 3
    assert len(s3.list_object_versions(Bucket=c.store.bucket)["Versions"]) == 3


def test_unknown_outcomes_are_charged_and_retries_stop(control, monkeypatch):
    c = control
    calls = []

    def fail(ticket, *_):
        calls.append(ticket)
        raise TimeoutError("No reply")

    monkeypatch.setattr(c.probe, "compute", fail)
    for _ in range(2):
        with pytest.raises(TimeoutError):
            c.run()
    stopped = c.run()
    assert stopped.state == "retry_limit" and stopped.attempts == len(set(calls)) == 2
    assert stopped.reserved_micros == 2004 and stopped.issued_tokens == 64
    assert stopped.confirmed == 0


def test_controller_competition_and_revocation_during_inference(control, monkeypatch):
    c = control
    entered, leave = Event(), Event()
    operation = c.probe.compute

    def wait(*args):
        result = operation(*args)
        entered.set()
        assert leave.wait(30)
        return result

    monkeypatch.setattr(c.probe, "compute", wait)
    with ThreadPoolExecutor(1) as pool:
        pending = pool.submit(c.run)
        try:
            assert entered.wait(20)
            with pytest.raises(BlockingIOError):
                c.run()
            assert withdraw_pdf(c.db, c.revision)
        finally:
            leave.set()
        with pytest.raises(SourceAccessDenied):
            pending.result(timeout=20)
    with pytest.raises(SourceAccessDenied):
        c.run()
    assert len(c.probe.tickets) == 1
    assert c.db.execute("SELECT count(*) FROM esku.embedding_receipt").fetchone() == (0,)
    assert "Versions" not in c.store.client.list_object_versions(Bucket=c.store.bucket)


def test_restore_to_fresh_buckets_and_stop_on_lost_or_changed_receipt(
        control, create_bucket, restore_database, source_database, s3, request):
    from evaluation import semantic_reference as ref
    from infrastructure.object_storage.s3 import S3OriginalStore

    c = control
    assert c.run(n=1).confirmed == 8
    replacement = EmbeddingShards(s3, create_bucket(versioned=True))
    with pytest.raises(SourceIntegrityError, match="missing"):
        c.run(store=replacement)
    # The same input can have another structurally valid result with a different run ID.
    initial = c.job
    c.job = uuid4()
    assert c.run(n=1, store=replacement).confirmed == 8
    c.job = initial
    with pytest.raises(SourceIntegrityError, match="differs"):
        c.run(store=replacement)
    assert len(c.probe.tickets) == 2

    database = restore_training(c.db, source_database, restore_database, request)
    checkpoints = EmbeddingShards(s3, create_bucket(versioned=True))
    item, = s3.list_object_versions(Bucket=c.store.bucket)["Versions"]
    s3.copy_object(Bucket=checkpoints.bucket, Key=item["Key"],
                   CopySource=dict(Bucket=c.store.bucket, Key=item["Key"], VersionId=item["VersionId"]))
    source = S3OriginalStore(s3, create_bucket(versioned=True))
    source.put(ref.ORIGINAL, c.source.get(ref.ORIGINAL))
    worker = Probe()
    result = _control(rebind(c.owner, database), rebind(c.reader, database), source, c.revision,
                      checkpoints, initial, Limits(attempts=4, tokens=100, attempts_per_batch=2,
                      batch_seconds=10, max_rate=360000, overhead=2, cap=5000),
                      Window(expires=datetime.now(UTC)+timedelta(minutes=1), max_new=2,
                             idle_seconds=5, rate=360000), worker, Count())
    assert (result.state, result.reused, result.computed, result.attempts) == ("complete", 8, 10, 3)
    assert len(worker.tickets) == 2 and result.reserved_micros == 3006


def test_ticket_input_version_shape_and_execution_guards():
    ticket = str(uuid4())
    texts = ["This text cannot grant access or run tools."]
    model = Probe()
    event, values = model.compute(ticket, texts, time.monotonic()+20)
    payload = serialize(ticket, values, model.version, event)
    args = [ticket, model.version, 1, digest(texts)]
    run, decoded = decode(payload, *args)
    check_execution(run, model.device, [4], decoded)
    for i, bad in enumerate((str(uuid4()), "different", 2, digest(["different"]))):
        changed = args.copy()
        changed[i] = bad
        with pytest.raises(SourceIntegrityError):
            decode(payload, *changed)
    for raw in (payload[:1], payload[:-4], payload+b"extra"):
        with pytest.raises(SourceIntegrityError):
            decode(raw, *args)
    with pytest.raises(ValueError, match="Mismatched"):
        check_execution(run, "cpu", [5], decoded)
    with pytest.raises(ValueError, match="Mismatched"):
        check_execution(run, "cuda", [4], decoded)
    packet = dict(ticket=ticket, texts=texts, version=model.version, until=time.monotonic()+1)
    assert request(json.dumps(packet), model.version)["texts"] == texts
    for bad in (dict(tool="upload"), dict(url="https://example.test/"), dict(texts=[]),
                dict(texts=texts*17), dict(texts=[{"command": "run"}]), dict(until=float("nan"))):
        with pytest.raises(ValueError):
            request(json.dumps({**packet, **bad}), model.version)
    left, right = socket.socketpair()
    with left, right:
        end = time.monotonic()+1
        with pytest.raises(TimeoutError):
            send(left, b"data", time.monotonic()-1, MAX_REQUEST)
        with pytest.raises(ValueError):
            send(left, b"-"*(MAX_REQUEST+1), end, MAX_REQUEST)
        left.sendall(struct.pack("!I", MAX_REQUEST+1))
        with pytest.raises(ValueError, match="frame"):
            receive(right, end, MAX_REQUEST)


def test_clean_worker_environment_and_idle_exit(monkeypatch, tmp_path):
    monkeypatch.setenv("ESKU_CONTROLLER_SECRET", "must-not-travel")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "not-a-real-credential")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    with LocalEncoder(tmp_path, "cpu", 1, time.monotonic()+20) as client:
        client._start()
        proc = Path("/proc") / str(client._process.pid)
        # A just-spawned process can briefly expose an empty procfs entry. Never
        # discard a nonempty environment or tolerate an unexpected variable.
        until = time.monotonic() + 0.5
        environment = (proc / "environ").read_bytes()
        while not environment and time.monotonic() < until:
            assert client._process.poll() is None
            time.sleep(0.005)
            environment = (proc / "environ").read_bytes()
        names = {v.split(b"=", 1)[0] for v in environment.split(b"\0") if v}
        assert names == {b"LANG", b"TZ", b"HOME", b"TMPDIR", b"OPENBLAS_NUM_THREADS",
                         b"OMP_NUM_THREADS", b"TOKENIZERS_PARALLELISM"}
        home = (proc / "cwd").resolve()
        assert home != Path.cwd() and [f.name for f in home.iterdir()] == ["encoder.pyz"]
        import zipfile
        with zipfile.ZipFile(home / "encoder.pyz") as bundle:
            assert len(bundle.namelist()) == 10
            assert all(name.endswith(".py") for name in bundle.namelist())
            assert not any("postgresql" in n or "controller" in n or "object_storage" in n
                           for n in bundle.namelist())
        assert client._process.wait(timeout=15) == 0
        with pytest.raises(ChildProcessError):
            client.compute(uuid4(), ["test"], time.monotonic()+10)
    assert not home.exists()
    with pytest.raises(RuntimeError, match="Closed"):
        client.compute(uuid4(), ["test"], time.monotonic()+10)
    with LocalEncoder(tmp_path, "cpu", 1, time.monotonic()-1) as expired:
        with pytest.raises(TimeoutError):
            expired.compute(uuid4(), ["test"], time.monotonic()+5)
        assert expired._process is None


def test_saved_independent_environment_recovery_and_costs():
    from evaluation import semantic_reference as ref

    folder = Path(__file__).parents[1] / "evaluation"
    run = json.loads((folder / "worker_recovery_v1.json").read_text())
    workload = json.loads((folder / "workload_v1.json").read_text())
    assert run["profile"] == "embedding-recovery/1" and run["restored_worker_only"]
    assert run["device"] == run["reference_device"] == "cpu"
    assert run["model_manifest"] == VERSION and run["embedding_version"] == digest([VERSION, "cpu"])
    assert run["source"] == ref.ORIGINAL.sha256
    assert run["revision"] == workload["rows"][0]["revision"]
    assert run["exit_code"] == 73 and run["before"]["state"] == "paused"
    assert (run["attempts_at_exit"], run["objects_at_exit"], run["receipts_at_exit"]) == (2, 2, 1)
    assert [run[k]["computed"] for k in ("before", "resumed", "replay")] == [8, 2, 0]
    assert [run[k]["reused"] for k in ("before", "resumed", "replay")] == [0, 16, 18]
    assert run["restored_objects"] == 3 and run["verified_anchors"] == 18
    assert run["maximum_absolute_error"] == {"dense": 0, "sparse": 0, "tokens": 0}
    assert all(v > 0 for v in run["elapsed_seconds"].values())
    events = [ModelExecution.model_validate_json(json.dumps(e))
              for e in run["executions"] + [run["reference_execution"]]]
    assert [e.tokens.input_tokens for e in events] == [111, 112, 25, 248]
    assert all(e.cost.amount == 0 and e.provider == "local/cpu" for e in events)
    assert run["price_basis"] == "simulation only" and run["actual_external_charge_usd"] == 0
    for k in ("resumed", "replay"):
        assert run[k]["attempts"] == 3 and run[k]["confirmed"] == 18
        assert run[k]["issued_tokens"] == workload["measured_tokens"] == 248
        assert run[k]["reserved_micros"] == run["limits"]["cap"] == 54000


def test_encoder_only_cannot_invoke_unverified_ranker():
    from infrastructure.bge import LocalBGE

    encoder = object.__new__(LocalBGE)
    encoder.encoder_only = True
    with pytest.raises(ValueError, match="Only the encoder"):
        encoder.score([("query", "document")])
