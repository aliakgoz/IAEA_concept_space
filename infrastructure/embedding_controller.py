"""Offline, serial embedding supervision. All state and credentials stay outside the encoder."""

import time
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb
from pydantic import AwareDatetime, Field

from core.knowledge_model.records import Record
from core.knowledge_model.source import SourceIntegrityError
from infrastructure.bge import FILES, VERSION, digest
from infrastructure.embedding_checkpoint import EmbeddingShards, Receipt
from infrastructure.hybrid_search import approved_source, numbered_passages, recheck
from infrastructure.local_encoder import LocalEncoder, check_execution
from infrastructure.postgresql.services import Service, ServiceDatabase
from infrastructure.workload import TOKENIZER, TokenLengths, measure_source


class Limits(Record):
    """Job totals across restarts. Monetary values are integer millionths of a simulated USD."""
    batch_size: int = Field(ge=1, le=16, default=8)
    batch_seconds: int = Field(ge=1, le=3600)
    attempts_per_batch: int = Field(ge=1, le=100)
    attempts: int = Field(ge=0, le=1_000_000)
    tokens: int = Field(ge=0, le=10**10)
    max_rate: int = Field(ge=0, le=10**12, default=0)
    cap: int = Field(ge=0, le=10**15, default=0)
    overhead: int = Field(ge=0, le=10**12, default=0)


class Window(Record):
    """Explicitly supplied for this invocation. Reopening cannot reset the job totals."""
    expires: AwareDatetime
    max_new: int = Field(ge=0, le=100000)
    idle_seconds: int = Field(ge=1, le=3600)
    rate: int = Field(ge=0, le=10**12, default=0)


@dataclass(frozen=True)
class Progress:
    job: UUID
    state: str
    total: int
    confirmed: int
    reused: int
    computed: int
    attempts: int
    issued_tokens: int
    reserved_micros: int
    external_cost_micros: int = 0


class _Defer(Exception):
    pass


class _Ledger:
    """Hold one session-level PostgreSQL lock. Each issue commits before inference."""

    def __init__(self, db, reader_id, job, revision, spec, limits, window):
        self.db, self.limits, self.window = db, limits, window
        if not db.autocommit:
            raise ValueError("Use a dedicated autocommit connection")
        if not db.execute("SELECT pg_try_advisory_lock(hashtextextended(%s, 0))",
                          ("embedding/" + str(revision),)).fetchone()[0]:
            raise BlockingIOError("A controller is already processing this revision")
        owner, = db.execute("SELECT principal_id FROM esku.current_service()").fetchone()
        self.key = (owner, job)
        db.execute("""INSERT INTO esku.embedding_plan
                       (owner_id, job_id, revision_id, reader_id, specification)
                       VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                   (*self.key, revision, reader_id, Jsonb(spec)))
        row = db.execute("""SELECT revision_id, reader_id, specification FROM esku.embedding_plan
                            WHERE owner_id=%s AND job_id=%s""", self.key).fetchone()
        if row != (revision, reader_id, spec):
            raise SourceIntegrityError("Cannot change pinned inputs, reader, device or job limits")
        self.by_batch = Counter()
        self.tokens = self.reserved = self.issued = self.attempts = 0
        for i, n, amount in db.execute(
                """SELECT ordinal, token_count, reserve_micros FROM esku.embedding_attempt
                   WHERE owner_id=%s AND job_id=%s""", self.key):
            self.by_batch[i] += 1
            self.attempts += 1
            self.tokens += n
            self.reserved += amount
        self.prior = {i: fields for i, *fields in db.execute(
            """SELECT ordinal, object_key, sha256, entries, run FROM esku.embedding_receipt
               WHERE owner_id=%s AND job_id=%s""", self.key)}

    def issue(self, ordinal, inputs, tokens, end):
        limits, window = self.limits, self.window
        seconds = limits.batch_seconds
        reserve = (window.rate * seconds + 3599) // 3600 + limits.overhead
        checks = (
            (self.issued >= window.max_new, "paused"),
            (window.rate > limits.max_rate, "price_limit"),
            (self.by_batch[ordinal] >= limits.attempts_per_batch, "retry_limit"),
            (self.attempts >= limits.attempts, "attempt_limit"),
            (self.tokens + tokens > limits.tokens, "token_limit"),
            (self.reserved + reserve > limits.cap, "cost_limit"),
        )
        for denied, reason in checks:
            if denied:
                raise _Defer(reason)
        start = time.monotonic()
        if start + seconds > end:
            raise _Defer("time_limit")
        ticket = uuid4()
        terms = dict(window=window.model_dump(mode="json"), inputs=inputs, seconds=seconds,
                     basis="offline-upper-bound/1")
        row = self.db.execute(
            """INSERT INTO esku.embedding_attempt
               (owner_id,job_id,ordinal,ticket,token_count,reserve_micros,terms)
               SELECT %s,%s,%s,%s,%s,%s,%s
               WHERE clock_timestamp() + make_interval(secs => %s) <= %s RETURNING ticket""",
            (*self.key, ordinal, ticket, tokens, reserve, Jsonb(terms), seconds, window.expires),
        ).fetchone()
        if not row:
            raise _Defer("time_limit")
        self.by_batch[ordinal] += 1
        self.issued += 1
        self.attempts += 1
        self.tokens += tokens
        self.reserved += reserve
        return ticket, start + seconds

    def confirm(self, ordinal: int, receipt: Receipt):
        fields = [receipt.key, receipt.sha256, receipt.count,
                  receipt.execution.model_dump(mode="json")]
        if ordinal in self.prior:
            # Version identifiers can change on a verified restore to a fresh bucket.
            if fields != self.prior[ordinal]:
                raise SourceIntegrityError("Stored result differs from the database receipt")
            return
        self.db.execute(
            """INSERT INTO esku.embedding_receipt
               (owner_id,job_id,ordinal,object_key,sha256,version_id,entries,run)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
            (*self.key, ordinal, receipt.key, receipt.sha256, receipt.version_id,
             receipt.count, Jsonb(fields[-1])),
        )


class _Batch:
    """EmbeddingShards calls encode only for a missing, unconfirmed object."""

    def __init__(self, model, ledger, ordinal, lengths, authorize):
        self.model, self.ledger = model, ledger
        self.ordinal, self.lengths, self.authorize = ordinal, lengths, authorize
        self.version, self.executions = model.version, []

    def encode(self, texts):
        ticket, end = self.ledger.issue(self.ordinal, digest(texts), sum(self.lengths),
                                        self.model.deadline)
        self.authorize()
        event, vectors = self.model.compute(ticket, texts, end)
        check_execution(event, self.model.device, self.lengths, vectors)
        self.executions.append(event)
        return vectors


def _control(controller, reader, originals, revision, checkpoints, job, limits, window,
             model, counter) -> Progress:
    if not isinstance(job, UUID) or not isinstance(revision, UUID):
        raise ValueError("A stable job ID and a source revision ID are required")
    if counter.fingerprint != FILES[TOKENIZER]:
        raise ValueError("Unknown tokenizer")
    with reader.connect(Service.READER) as conn:
        reader_id, = conn.execute("SELECT principal_id FROM esku.current_service()").fetchone()

    def authorize():
        recheck(reader, revision)

    source, order = approved_source(reader, originals, revision)
    authorize()
    record = measure_source(source, order, counter)
    if record["state"] != "measured":
        raise ValueError("Review source layout and complete paragraph lengths before dispatch")
    passages = list(numbered_passages(source, order).values())
    lengths = [item["tokens"] for item in record["lengths"]]
    plan = dict(profile="local-controller/1", workload=digest(record), reading=order.profile,
                code=model.code, model_manifest=VERSION, device=model.device, version=model.version,
                tokenizer=counter.fingerprint, original=record["sha256"], count=len(passages),
                limits=limits.model_dump(mode="json"))
    reused = computed = 0
    state = "complete"
    with controller.connect(Service.CONTROLLER) as db:
        ledger = _Ledger(db, reader_id, job, revision, plan, limits, window)
        size = limits.batch_size
        for ordinal, offset in enumerate(range(0, len(passages), size)):
            entries = passages[offset:offset + size]
            batch = _Batch(model, ledger, ordinal, lengths[offset:offset + size], authorize)
            try:
                result = checkpoints.segment(revision, entries, batch, authorize,
                                             read_only=ordinal in ledger.prior)
            except _Defer as pause:
                state = str(pause)
                break
            if result is None:
                raise SourceIntegrityError("Confirmed object missing. Restore the checkpoint first.")
            receipt, vectors = result
            check_execution(receipt.execution, model.device, batch.lengths, vectors)
            authorize()
            ledger.confirm(ordinal, receipt)
            if receipt.reused:
                reused += receipt.count
            else:
                computed += receipt.count
        authorize()
        return Progress(job, state, len(passages), reused + computed, reused, computed,
                        ledger.attempts, ledger.tokens, ledger.reserved)


def run_local(controller: ServiceDatabase, reader: ServiceDatabase, originals, revision: UUID,
              checkpoints: EmbeddingShards, *, job: UUID, limits: Limits, window: Window,
              models: Path, device: str, interpreter: Path | None = None) -> Progress:
    """No provider client. Supply explicit limits and the same job UUID after interruption."""
    limits = Limits.model_validate(limits.model_dump())
    window = Window.model_validate(window.model_dump())
    if device not in ("cpu", "cuda"):
        raise ValueError("Unsupported local device")
    until = time.monotonic() + (window.expires - datetime.now(UTC)).total_seconds()
    with LocalEncoder(models, device, window.idle_seconds, until, interpreter=interpreter) as model:
        return _control(controller, reader, originals, revision, checkpoints, job, limits, window,
                        model, TokenLengths(models))
