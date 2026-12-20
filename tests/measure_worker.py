"""Explicit offline recovery experiment. No external service endpoints or publisher inputs."""

import json
import multiprocessing
import os
import subprocess
import time
from contextlib import ExitStack
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import psycopg
from semantic_fixture import rebind, restore_training, training

from evaluation import semantic_reference as ref
from infrastructure.bge import LocalBGE, VERSION, digest
from infrastructure.embedding_checkpoint import EmbeddingShards, resume_embeddings
from infrastructure.embedding_controller import Limits, Window, run_local
from infrastructure.hybrid_search import approved_passages
from infrastructure.object_storage.s3 import S3OriginalStore
from infrastructure.postgresql.services import Service


def execute(s3, source_bucket, checkpoint_bucket, controller, reader, revision, job, limits, n,
            *, interpreter=None):
    return run_local(
        controller, reader, S3OriginalStore(s3, source_bucket), revision,
        EmbeddingShards(s3, checkpoint_bucket), job=job, limits=limits,
        window=Window(expires=datetime.now(UTC) + timedelta(minutes=18), max_new=n,
                      idle_seconds=45, rate=360000),
        models=Path(os.environ["ESKU_MODEL_ROOT"]), device=os.environ["ESKU_DEVICE"],
        interpreter=interpreter,
    )


def interrupt(source, results, controller, reader, revision, job, limits):
    from conftest import _s3_client

    client = _s3_client(*(os.environ["ESKU_TEST_S3_" + name]
                          for name in ("ENDPOINT", "ACCESS_KEY", "SECRET_KEY")))
    put = client.put_object

    def lose_reply(**request):
        assert request["Bucket"] == results
        put(**request)
        os._exit(73)  # Terminate this controller after the second object, before the receipt.

    client.put_object = lose_reply
    execute(client, source, results, controller, reader, revision, job, limits, 3)


def test_recover_worker(source_database, service_factory, restore_database, s3, create_bucket, request, tmp_path):
    with training(source_database, service_factory, s3, create_bucket) as ctx:
        db, reader, original, revision, source = ctx
        _, control = service_factory(Service.CONTROLLER)
        results = create_bucket(versioned=True)
        job = uuid4()
        limits = Limits(batch_seconds=180, attempts_per_batch=2, attempts=3, tokens=248,
                        max_rate=360000, cap=54000)
        device = os.environ["ESKU_DEVICE"]
        clock = time.monotonic
        t0 = clock()
        first = execute(s3, source, results, control, reader, revision, job, limits, 1)
        t1 = clock()
        assert (first.confirmed, first.attempts, first.state) == (8, 1, "paused")
        child = multiprocessing.get_context("spawn").Process(
            target=interrupt, args=(source, results, control, reader, revision, job, limits))
        child.start()
        child.join(timeout=240)
        if child.is_alive():
            child.kill()
            child.join()
        assert child.exitcode == 73
        t2 = clock()

        def counts(conn):
            return conn.execute("""SELECT (SELECT count(*) FROM esku.embedding_attempt),
                                          (SELECT count(*) FROM esku.embedding_receipt)""").fetchone()

        assert counts(db) == (2, 1)
        saved = s3.list_object_versions(Bucket=results)["Versions"]
        assert len(saved) == 2

        primary = s3
        portable = os.environ.get("ESKU_PORTABLE_DRILL") == "1"
        if portable:
            from portable_fixture import activate, empty_cluster, make_dump, restore_dump
            from infrastructure.portable_backup import Approval, Store, Stores, current_state, export_backup, restore_objects

            folder, dump = tmp_path / "sealed", tmp_path / "local.sql"
            origin = Stores(Store(s3, source), Store(s3, results))
            make_dump(source_database, dump)
            seal = export_backup(db, origin, dump, folder)
            latest = current_state(db)
            assert latest.attempts == 2 and len(latest.unconfirmed) == 1 and latest.reserve_micros == 36000
            decision = Approval(seal, latest, True, frozenset(latest.unconfirmed))
            stack = ExitStack()
            request.addfinalizer(stack.close)
            admin, database, target = stack.enter_context(empty_cluster(tmp_path / "independent"))
            restore_dump(admin, database, folder, decision)
            assert restore_objects(admin, target, folder, decision) == (3, 0)
            assert restore_objects(admin, target, folder, decision) == (0, 3)
            restored_control, restored_reader = (
                activate(admin, database, next(r for r in latest.roles if r.startswith("esku_" + role + "_")))
                for role in ("controller", "reader"))
            s3 = target.originals.client
            copy_source, copy_results = target.originals.bucket, target.results.bucket
            recovered = S3OriginalStore(s3, copy_source)
            assert recovered.get(ref.ORIGINAL) == ref.PDF
        else:
            # Restore from committed database state and separately copied versioned objects.
            database = restore_training(db, source_database, restore_database, request)
            copy_source, copy_results = create_bucket(versioned=True), create_bucket(versioned=True)
            recovered = S3OriginalStore(s3, copy_source)
            recovered.put(ref.ORIGINAL, original.get(ref.ORIGINAL))
            assert recovered.get(ref.ORIGINAL) == ref.PDF
            for item in saved:
                response = s3.copy_object(
                    Bucket=copy_results, Key=item["Key"],
                    CopySource=dict(Bucket=results, Key=item["Key"], VersionId=item["VersionId"]))
                assert response["VersionId"] != item["VersionId"]
            restored_control, restored_reader = rebind(control, database), rebind(reader, database)
        interpreter = None
        if os.environ.get("ESKU_RESUME_PYTHON"):
            interpreter = Path(os.environ["ESKU_RESUME_PYTHON"])
            subprocess.run([str(interpreter), "-I", "-c",
                            "from importlib.util import find_spec; "
                            "assert not any(map(find_spec, ('boto3','botocore','psycopg','temporalio',"
                            "'redis','neo4j','qdrant_client')))"], env={}, timeout=10, check=True)
        t3 = clock()
        second = execute(s3, copy_source, copy_results, restored_control, restored_reader,
                         revision, job, limits, 3, interpreter=interpreter)
        t4 = clock()
        assert (second.confirmed, second.reused, second.computed, second.state) == (18, 16, 2, "complete")
        assert (second.attempts, second.issued_tokens, second.reserved_micros) == (3, 248, 54000)
        third = execute(s3, copy_source, copy_results, restored_control, restored_reader,
                        revision, job, limits, 0, interpreter=interpreter)
        assert (third.reused, third.computed, third.attempts, third.state) == (18, 0, 3, "complete")
        assert len(s3.list_object_versions(Bucket=copy_results)["Versions"]) == 3
        assert len(primary.list_object_versions(Bucket=results)["Versions"]) == 2
        assert counts(db) == (2, 1)
        with psycopg.connect(database, autocommit=True) as check:
            assert counts(check) == (3, 3)
            receipts = check.execute("""SELECT entries, sha256, run FROM esku.embedding_receipt
                                        ORDER BY ordinal""").fetchall()
            assert [n for n, _, _ in receipts] == [8, 8, 2]

        # Independently verify each anchor and representation against uninterrupted inference.
        version = digest([VERSION, device])
        rows = approved_passages(restored_reader, recovered, revision)
        reference = json.loads((Path(__file__).parents[1] / "evaluation/hybrid_en_v2.json").read_text())
        assert reference["original"] == ref.ORIGINAL.sha256
        assert list(rows) == list(reference["evidence"])
        for key, passage in rows.items():
            target = reference["evidence"][key]
            assert str(passage.block) == target["block"]
            assert [dict(page=a.page, line=a.line, box=list(a.box), statement=str(a.statement.id))
                    for a in passage.anchors] == target["lines"]
        segments = list(resume_embeddings(
            restored_reader, recovered, revision, EmbeddingShards(s3, copy_results),
            SimpleNamespace(version=version), max_new=0))
        assert [r.sha256 for r, _ in segments] == [checksum for _, checksum, _ in receipts]
        vectors = [v for _, part in segments for v in part.values()]
        model = LocalBGE(Path(os.environ["ESKU_MODEL_ROOT"]), "cpu")
        fresh = model.encode([p.text for p in rows.values()])
        differences = dict(dense=0.0, sparse=0.0, tokens=0.0)
        for a, b in zip(vectors, fresh, strict=True):
            assert a.sparse.keys() == b.sparse.keys()
            for kind, left, right in (
                ("dense", a.dense, b.dense), ("tokens", a.tokens, b.tokens),
                ("sparse", np.array([a.sparse[t] for t in b.sparse]), np.array(list(b.sparse.values()))),
            ):
                np.testing.assert_allclose(left, right, atol=1e-5, rtol=1e-7)
                differences[kind] = max(differences[kind], float(np.max(np.abs(left-right))))

        def summary(status):
            data = asdict(status)
            del data["job"]
            return data

        report = dict(
            profile="embedding-portable/1" if portable else "embedding-recovery/1",
            restored_worker_only=interpreter is not None,
            worker_code=db.execute("SELECT specification->>'code' FROM esku.embedding_plan").fetchone()[0],
            source=ref.ORIGINAL.sha256, revision=str(revision),
            device=device, reference_device="cpu", model_manifest=VERSION, embedding_version=version,
            limits=limits.model_dump(), price_basis="simulation only", actual_external_charge_usd=0,
            before=summary(first), exit_code=child.exitcode, attempts_at_exit=2,
            receipts_at_exit=1, objects_at_exit=len(saved), resumed=summary(second),
            replay=summary(third), verified_anchors=len(rows), restored_objects=len(segments),
            rtol=1e-7, atol=1e-5, maximum_absolute_error=differences,
            elapsed_seconds=dict(first=round(t1-t0, 3), interruption=round(t2-t1, 3),
                                 restore=round(t3-t2, 3), resumed=round(t4-t3, 3)),
            executions=[event for _, _, event in receipts],
            reference_execution=model.executions[-1].model_dump(mode="json"),
        )
    with Path(os.environ["ESKU_RESULT"]).open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write("\n")
