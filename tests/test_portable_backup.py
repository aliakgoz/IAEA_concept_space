"""Recovery checks on independently provisioned, disposable private stores."""

import json
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pytest
from psycopg import errors, sql

from portable_fixture import activate, empty_cluster, make_dump, restore_dump
from test_embedding_controller import Count, Probe, control

from core.knowledge_model.source import SourceIntegrityError
from infrastructure.embedding_checkpoint import EmbeddingShards
from infrastructure.embedding_controller import Limits, Window, _control
from infrastructure.object_storage.s3 import S3OriginalStore
from infrastructure.portable_backup import (
    Approval, Store, Stores, check_backup, current_state, export_backup, restore_objects,
)
from infrastructure.postgresql.services import Service
from infrastructure.postgresql.source_repository import SourceRepository


def save(c, dsn, root):
    dump = root / "outside.sql"
    make_dump(dsn, dump)
    origin = Stores(Store(c.source._client, c.source._bucket), Store(c.store.client, c.store.bucket))
    folder = root / "transfer"
    stamp = export_backup(c.db, origin, dump, folder)
    latest = current_state(c.db)
    return folder, Approval(stamp, latest, True, frozenset(latest.unconfirmed))


def test_separate_cluster_after_lost_reply_and_interrupted_object_transfer(
        control, source_database, tmp_path, monkeypatch):
    from datetime import UTC, datetime, timedelta

    c = control
    assert c.run(n=1).confirmed == 8
    origin = c.store.client
    put = origin.put_object

    def lost_reply(**kwargs):
        put(**kwargs)
        raise TimeoutError("unconfirmed")

    with monkeypatch.context() as patch:
        patch.setattr(origin, "put_object", lost_reply)
        with pytest.raises(TimeoutError):
            c.run()
    folder, approval = save(c, source_database, tmp_path)
    assert (approval.latest.attempts, approval.latest.reserve_micros) == (2, 2004)
    assert len(approval.reviewed_attempts) == 1
    with pytest.raises(SourceIntegrityError, match="unconfirmed"):
        check_backup(folder, replace(approval, reviewed_attempts=frozenset()))
    with empty_cluster(tmp_path / "replacement") as (admin, dsn, stores):
        assert origin.meta.endpoint_url != stores.results.client.meta.endpoint_url
        assert c.db.info.port != admin.info.port
        restore_dump(admin, dsn, folder, approval)
        user = next(x for x in approval.latest.roles if x.startswith("esku_controller_"))
        reader_login = next(x for x in approval.latest.roles if x.startswith("esku_reader_"))
        assert current_state(admin) == approval.latest
        # Reject an added role privilege even with identical application rows.
        admin.execute(sql.SQL("GRANT SELECT ON esku.pdf_permit TO {}").format(sql.Identifier(user)))
        with pytest.raises(SourceIntegrityError, match="approved snapshot"):
            restore_objects(admin, stores, folder, approval)
        admin.execute(sql.SQL("REVOKE SELECT ON esku.pdf_permit FROM {}").format(sql.Identifier(user)))
        with monkeypatch.context() as patch:
            put = stores.results.client.put_object
            patch.setattr(stores.results.client, "put_object", lost_reply)
            with pytest.raises(TimeoutError):
                restore_objects(admin, stores, folder, approval)
        assert restore_objects(admin, stores, folder, approval) == (2, 1)
        assert restore_objects(admin, stores, folder, approval) == (0, 3)
        owner = activate(admin, dsn, user)
        reader = activate(admin, dsn, reader_login)
        with owner.connect(Service.CONTROLLER) as db:
            with pytest.raises(errors.InsufficientPrivilege):
                db.execute("SELECT * FROM esku.pdf_permit")
        with reader.connect(Service.READER) as db:
            with pytest.raises(errors.InsufficientPrivilege):
                db.execute("SELECT * FROM esku.embedding_attempt")
        original = S3OriginalStore(stores.originals.client, stores.originals.bucket)
        shards = EmbeddingShards(stores.results.client, stores.results.bucket)
        limits = Limits(attempts=4, tokens=100, attempts_per_batch=2, batch_seconds=10,
                        max_rate=360000, overhead=2, cap=5000)
        window = Window(expires=datetime.now(UTC)+timedelta(minutes=2), idle_seconds=5,
                        max_new=3, rate=360000)
        probe = Probe()
        result = _control(owner, reader, original, c.revision, shards, c.job, limits, window, probe, Count())
        assert (result.confirmed, result.reused, result.computed) == (18, 16, 2)
        assert (result.attempts, result.reserved_micros) == (3, 3006)
        assert len(probe.tickets) == 1
        with pytest.raises(SourceIntegrityError, match="approved snapshot"):
            restore_objects(admin, stores, folder, approval)


def test_reject_stale_attempt_grant_and_changed_archive(control, source_database, tmp_path):
    c = control
    c.run(n=1)
    folder, approved = save(c, source_database, tmp_path)
    archive = check_backup(folder, approved)
    for changed in [replace(approved, fenced=False), replace(approved, seal="0"*64),
                    replace(approved, latest=approved.latest.model_copy(update={"open_spending": (uuid4(),)}))]:
        with pytest.raises(SourceIntegrityError):
            check_backup(folder, changed)
    principal, = c.db.execute("SELECT reader_id FROM esku.embedding_plan").fetchone()
    repo = SourceRepository(c.db)
    repo.revoke_original_read(revision_id=c.revision, principal_id=principal)
    with pytest.raises(SourceIntegrityError, match="Stale"):
        check_backup(folder, replace(approved, latest=current_state(c.db)))
    repo.grant_original_read(revision_id=c.revision, principal_id=principal)
    assert current_state(c.db) == approved.latest
    c.run(n=1)
    with pytest.raises(SourceIntegrityError, match="Stale"):
        check_backup(folder, replace(approved, latest=current_state(c.db)))
    for name in ["database.sql", archive.items[0].sha256, "manifest.json"]:
        target = folder / name
        raw = target.read_bytes()
        target.write_bytes(raw[:-1] + bytes([raw[-1]^1]))
        with pytest.raises(SourceIntegrityError):
            check_backup(folder, approved)
        target.write_bytes(raw)
    (folder / archive.items[0].sha256).unlink()
    with pytest.raises(SourceIntegrityError, match="missing"):
        check_backup(folder, approved)


def test_backup_refuses_ambiguous_store_histories(control, source_database, tmp_path):
    c = control
    c.run(n=1)
    s3, bucket = c.store.client, c.store.bucket
    key = s3.list_objects_v2(Bucket=bucket)["Contents"][0]["Key"]
    s3.put_object(Bucket=bucket, Key=key, Body=b"other")
    with pytest.raises(SourceIntegrityError, match="Ambiguous"):
        save(c, source_database, tmp_path)
    assert not (tmp_path / "transfer/manifest.json").exists()
    second = tmp_path / "second"
    second.mkdir()
    s3.delete_object(Bucket=bucket, Key=key)
    with pytest.raises(SourceIntegrityError, match="Delete marker"):
        save(c, source_database, second)


def test_recorded_cpu_handoff_preserves_work_and_scope():
    record = json.loads(Path("evaluation/portable_recovery_v1.json").read_text())
    assert record["restored_worker_only"] and record["profile"] == "embedding-portable/1"
    assert (record["exit_code"], record["receipts_at_exit"], record["objects_at_exit"]) == (73, 1, 2)
    assert (record["resumed"]["reused"], record["resumed"]["computed"]) == (16, 2)
    assert record["verified_anchors"] == record["replay"]["reused"] == 18
    assert record["resumed"]["reserved_micros"] == 54000
    assert record["replay"]["computed"] == record["actual_external_charge_usd"] == 0
    assert set(record["maximum_absolute_error"]) == {"dense", "sparse", "tokens"}
    assert max(record["maximum_absolute_error"].values()) <= record["atol"]
