"""Sealed offline handoff between private, dedicated stores. No service keys in archives."""

import hashlib
import json
import os
import re
from base64 import b64encode
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from psycopg import sql
from pydantic import Field

from core.knowledge_model.records import Record
from core.knowledge_model.source import SourceIntegrityError
from infrastructure.embedding_format import MAX_BYTES, decode
from infrastructure.local_encoder import check_execution

_HEX = r"^[a-f0-9]{64}$"
_MAX_MANIFEST = 32 * 1024**2


class State(Record):
    rows: str = Field(pattern=_HEX)
    roles: tuple[str, ...]
    attempts: int
    reserve_micros: int
    unconfirmed: tuple[UUID, ...]
    open_spending: tuple[UUID, ...]


class Item(Record):
    store: Literal["originals", "results"]
    key: str = Field(pattern=r"^(sha256|embedding/v1)/[a-f0-9]{64}$")
    sha256: str = Field(pattern=_HEX)
    size: int = Field(ge=1, le=MAX_BYTES)
    version: str = Field(min_length=1, max_length=1024)


class Archive(Record):
    schema_id: Literal["esku-handoff/1"]
    state: State
    dump_sha256: str = Field(pattern=_HEX)
    items: tuple[Item, ...]


@dataclass(frozen=True)
class Store:
    client: object
    bucket: str


@dataclass(frozen=True)
class Stores:
    originals: Store
    results: Store

    def __post_init__(self):
        if self.originals.bucket == self.results.bucket:
            raise ValueError("Use separate original and result buckets")


@dataclass(frozen=True)
class Approval:
    """Obtain from a trusted custodian outside the archive after stopping writers."""
    seal: str
    latest: State
    fenced: bool
    reviewed_attempts: frozenset[UUID]


def _permissions(db, roles, check):
    # Login enablement and passwords change on restore. Effective application ACLs must not.
    for name in roles:
        valid = db.execute(
            """SELECT NOT (rolinherit OR rolsuper OR rolcreaterole OR rolcreatedb OR rolbypassrls
                      OR rolreplication OR EXISTS (SELECT 1 FROM pg_auth_members WHERE member=r.oid))
               FROM pg_roles r WHERE rolname=%s""", (name,)).fetchone()
        if valid != (True,):
            raise SourceIntegrityError("Missing or elevated service role")
    for query in (
        """SELECT grantee,table_name,column_name,privilege_type,is_grantable
           FROM information_schema.column_privileges WHERE table_schema='esku'""",
        """SELECT grantee,table_name,privilege_type,is_grantable
           FROM information_schema.table_privileges WHERE table_schema='esku'""",
        """SELECT CASE WHEN a.grantee=0 THEN 'PUBLIC' ELSE pg_get_userbyid(a.grantee) END,
                  p.oid::regprocedure::text,a.privilege_type,a.is_grantable FROM pg_proc p,
                  LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
           WHERE p.pronamespace='esku'::regnamespace""",
        """SELECT CASE WHEN a.grantee=0 THEN 'PUBLIC' ELSE pg_get_userbyid(a.grantee) END,
                  a.privilege_type,a.is_grantable FROM pg_namespace n,
                  LATERAL aclexplode(coalesce(n.nspacl,acldefault('n',n.nspowner))) a
           WHERE n.nspname='esku'""",
    ):
        allowed = set(roles) | {"PUBLIC"}
        grants = sorted(row for row in db.execute(query) if row[0] in allowed)
        check.update(json.dumps(grants).encode() + b"\n")


def _inspect(db):
    """Read one consistent administrative snapshot. Partial RLS visibility is an error."""
    if not db.autocommit or db.info.transaction_status:
        raise ValueError("Use a dedicated idle operator connection")
    with db.transaction():
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        db.execute("SET LOCAL row_security = off")
        db.execute("SET LOCAL search_path = pg_catalog, pg_temp")
        db.execute("SET LOCAL TIME ZONE 'UTC'")
        db.execute("SET LOCAL DateStyle = 'ISO, YMD'")
        tables = [name for name, in db.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname='esku' ORDER BY tablename COLLATE \"C\"")]
        check = hashlib.sha256()
        for name in tables:
            check.update(json.dumps(name).encode()+b"\n")
            query = sql.SQL(
                "SELECT sha256(convert_to(to_jsonb(t)::text, 'UTF8')) AS h FROM esku.{} t ORDER BY h"
            ).format(sql.Identifier(name))
            with db.cursor(name="check_rows") as stream:
                stream.execute(query)
                for checksum, in stream:
                    check.update(checksum)
        roles = []
        for login, service, principal in db.execute(
                "SELECT login_name,service,principal_id FROM esku.service_identity ORDER BY login_name"):
            if login != f"esku_{service}_{principal.hex}":
                raise SourceIntegrityError("Unexpected service login")
            roles.append(login)
        _permissions(db, roles, check)
        costs = db.execute(
            "SELECT count(*),coalesce(sum(reserve_micros),0) FROM esku.embedding_attempt"
        ).fetchone()
        missing = tuple(t for t, in db.execute(
            """SELECT a.ticket FROM esku.embedding_attempt a LEFT JOIN esku.embedding_receipt r
               USING (owner_id,job_id,ordinal) WHERE r.ordinal IS NULL ORDER BY a.ticket"""))
        open_spending = tuple(t for t, in db.execute(
            "SELECT id FROM esku.budget_reservation WHERE status IN ('reserved','claimed') ORDER BY id"))
        state = State(rows=check.hexdigest(), roles=tuple(roles), attempts=costs[0],
                      reserve_micros=int(costs[1]), unconfirmed=missing, open_spending=open_spending)
        sources = {"sha256/"+h: int(size) for h, size in db.execute(
            """SELECT DISTINCT record #>> '{original,sha256}',record #>> '{original,byte_count}'
               FROM esku.source_revision""")}
        results = {}
        for key, sha in db.execute("SELECT object_key,sha256 FROM esku.embedding_receipt"):
            if results.setdefault(key, sha) != sha:
                raise SourceIntegrityError("Conflicting result receipts")
        orphan_terms = {}
        for version, device, inputs, tokens in db.execute(
            """SELECT p.specification->>'version',p.specification->>'device',
                      a.terms->>'inputs',a.token_count
               FROM esku.embedding_attempt a JOIN esku.embedding_plan p USING (owner_id, job_id)
               LEFT JOIN esku.embedding_receipt r USING (owner_id,job_id,ordinal)
               WHERE r.ordinal IS NULL"""):
            orphan_terms[(version, inputs, tokens)] = device
        return state, sources, results, orphan_terms


def current_state(db) -> State:
    return _inspect(db)[0]


def _inventory(store):
    client, bucket = store.client, store.bucket
    if client.get_bucket_versioning(Bucket=bucket).get("Status") != "Enabled":
        raise SourceIntegrityError("Versioning required")
    versions = {}
    for page in client.get_paginator("list_object_versions").paginate(Bucket=bucket):
        if page.get("DeleteMarkers"):
            raise SourceIntegrityError("Delete marker requires review")
        for entry in page.get("Versions", []):
            key, vid = entry["Key"], entry["VersionId"]
            if (not entry["IsLatest"] or vid in ("", "null", None) or key in versions
                    or not 0 < entry["Size"] <= MAX_BYTES):
                raise SourceIntegrityError("Ambiguous or oversized object history")
            versions[key] = vid
    return versions


def _read(store, key, version):
    response = store.client.get_object(Bucket=store.bucket, Key=key, VersionId=version)
    with closing(response["Body"]) as body:
        if response.get("VersionId") != version or not 0 < response["ContentLength"] <= MAX_BYTES:
            raise SourceIntegrityError("Invalid object version")
        raw = body.read(MAX_BYTES+1)
    sha = hashlib.sha256(raw).hexdigest()
    if len(raw) != response["ContentLength"] or (
            key.startswith("embedding/") and response["Metadata"].get("sha256") != sha):
        raise SourceIntegrityError("Damaged portable object")
    return raw, sha


def _unconfirmed(raw, key, terms):
    # An acknowledged object has a database hash. A lost reply still needs a matching issue.
    try:
        end = 4 + int.from_bytes(raw[:4], "little")
        if not 4 < end <= 4 + 1024**2 or end > len(raw):
            raise ValueError
        header = json.loads(raw[4:end])
        t = header["execution"]
        version, inputs = header["version"], t["input_refs"][0]
        device = terms[(version, inputs, t["tokens"]["input_tokens"])]
        lengths = [length + 1 for length, _ in header["rows"]]
        event, vectors = decode(raw, key.split("/")[-1], version, len(lengths), inputs)
        check_execution(event, device, lengths, vectors)
    except (KeyError, ValueError, IndexError, TypeError, OverflowError) as exc:
        raise SourceIntegrityError("Unrelated or invalid unconfirmed result") from exc


def _sync(directory):
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _publish(target, chunks):
    # Unsealed files are invisible to restore. The caller owns this private directory.
    temp = target.parent / (uuid4().hex+".partial")
    with temp.open("xb") as out:
        for block in chunks:
            out.write(block)
        out.flush()
        os.fsync(out.fileno())
    os.replace(temp, target)
    _sync(target.parent)


def _blocks(stream):
    return iter(lambda: stream.read(1024**2), b"")


def _sha(path):
    if path.is_symlink() or not path.is_file() or not path.stat().st_size:
        raise SourceIntegrityError("Backup component missing or unsafe")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def export_backup(db, stores: Stores, dump: Path, directory: Path) -> str:
    """Use a fresh trusted PostgreSQL dump from the same quiescent database."""
    state, sources, receipts, terms = _inspect(db)
    if dump.is_symlink() or not dump.is_file():
        raise SourceIntegrityError("Missing trusted dump")
    directory.mkdir(mode=0o700, exist_ok=False)
    archive = directory / "database.sql"
    with dump.open("rb") as source:
        _publish(archive, _blocks(source))
    dump_hash = _sha(archive)
    items = []
    for label, store in (("originals", stores.originals), ("results", stores.results)):
        versions = _inventory(store)
        if label == "originals" and set(versions) != sources.keys():
            raise SourceIntegrityError("Incomplete or unrelated originals")
        if label == "results" and not receipts.keys() <= versions.keys():
            raise SourceIntegrityError("Missing confirmed result")
        prefix = "sha256/" if label == "originals" else "embedding/v1/"
        for key, version in sorted(versions.items()):
            if not re.fullmatch(prefix+r"[a-f0-9]{64}", key):
                raise SourceIntegrityError("Unexpected storage key")
            raw, sha = _read(store, key, version)
            if label == "originals" and (sources[key] != len(raw) or key != prefix+sha):
                raise SourceIntegrityError("Wrong source bytes")
            if label == "results" and key in receipts and receipts[key] != sha:
                raise SourceIntegrityError("Wrong result bytes")
            if label == "results" and key not in receipts:
                _unconfirmed(raw, key, terms)
            _publish(directory / sha, (raw,))
            items.append(Item(store=label, key=key, sha256=sha, version=version, size=len(raw)))
        if _inventory(store) != versions:
            raise SourceIntegrityError("Source storage changed during backup")
    if current_state(db) != state:
        raise SourceIntegrityError("Database changed during backup")
    data = Archive(schema_id="esku-handoff/1", state=state, dump_sha256=dump_hash,
                   items=tuple(items)).model_dump_json().encode()
    if len(data) > _MAX_MANIFEST:
        raise SourceIntegrityError("Split the backup into smaller databases")
    _publish(directory / "manifest.json", (data,))
    _sync(directory.parent)
    return hashlib.sha256(data).hexdigest()


def check_backup(directory: Path, approval: Approval) -> Archive:
    """Verify before SQL restore. The seal and current ledger must come from outside this copy."""
    if approval.fenced is not True or approval.latest.open_spending:
        raise SourceIntegrityError("Fence previous writers and reconcile external reservations")
    if frozenset(approval.latest.unconfirmed) != approval.reviewed_attempts:
        raise SourceIntegrityError("Review unconfirmed attempts without releasing the hold")
    manifest = directory / "manifest.json"
    if (directory.is_symlink() or directory.stat().st_mode & 0o077
            or manifest.is_symlink() or not manifest.is_file() or manifest.stat().st_size > _MAX_MANIFEST):
        raise SourceIntegrityError("Unsafe or incomplete backup")
    raw = manifest.read_bytes()
    if hashlib.sha256(raw).hexdigest() != approval.seal:
        raise SourceIntegrityError("Wrong seal")
    record = Archive.model_validate_json(raw)
    if record.state != approval.latest:
        raise SourceIntegrityError("Stale database, grant or ledger")
    if _sha(directory / "database.sql") != record.dump_sha256:
        raise SourceIntegrityError("Damaged database dump")
    for item in record.items:
        path = directory / item.sha256
        if _sha(path) != item.sha256 or path.stat().st_size != item.size:
            raise SourceIntegrityError("Damaged file in backup")
    return record


def restore_objects(db, stores: Stores, directory: Path, approval: Approval) -> tuple[int, int]:
    """Reconcile a restored DB before copying. Retrying a partial transfer never overwrites."""
    record = check_backup(directory, approval)
    if current_state(db) != record.state:
        raise SourceIntegrityError("Restored database differs from the approved snapshot")
    copied = reused = 0
    for label, store in (("originals", stores.originals), ("results", stores.results)):
        items = {item.key: item for item in record.items if item.store == label}
        versions = _inventory(store)
        if not versions.keys() <= items.keys():
            raise SourceIntegrityError("Unrelated objects at destination")
        for key, item in items.items():
            if key not in versions:
                path = directory / item.sha256
                if path.is_symlink() or path.stat().st_size != item.size:
                    raise SourceIntegrityError("Changed transfer input")
                raw = path.read_bytes()
                if hashlib.sha256(raw).hexdigest() != item.sha256:
                    raise SourceIntegrityError("Changed transfer bytes")
                response = store.client.put_object(
                    Bucket=store.bucket, Key=key, Body=raw, IfNoneMatch="*", ContentLength=item.size,
                    ChecksumSHA256=b64encode(bytes.fromhex(item.sha256)).decode(),
                    Metadata={"sha256": item.sha256})
                versions[key] = response.get("VersionId")
                if versions[key] in ("", None, "null"):
                    raise SourceIntegrityError("Missing destination version")
                copied += 1
            else:
                reused += 1
            verified, sha = _read(store, key, versions[key])
            if sha != item.sha256 or len(verified) != item.size:
                raise SourceIntegrityError("Destination mismatch")
        if _inventory(store) != versions:
            raise SourceIntegrityError("Destination changed during restore")
    if current_state(db) != record.state:
        raise SourceIntegrityError("Restored state changed. Keep services offline.")
    return copied, reused
