"""Interruptible embedding batches for a trusted controller and a private, versioned S3 store."""

import hashlib
from base64 import b64encode
from contextlib import closing
from dataclasses import dataclass
from uuid import UUID

from botocore.exceptions import ClientError

from core.knowledge_model.execution import ModelExecution
from core.knowledge_model.source import SourceIntegrityError
from core.knowledge_model.structure import PROFILE
from infrastructure.bge import digest
from infrastructure.embedding_format import MAX_BYTES, SCHEMA, decode, serialize
from infrastructure.hybrid_search import approved_passages, recheck


@dataclass(frozen=True)
class Receipt:
    key: str
    sha256: str
    version_id: str
    count: int
    reused: bool
    execution: ModelExecution


class EmbeddingShards:
    """Only the trusted controller has store credentials. Keep originals in another bucket."""

    def __init__(self, client, bucket):
        if client.get_bucket_versioning(Bucket=bucket).get("Status") != "Enabled":
            raise ValueError("Checkpoints require bucket versioning")
        self.client, self.bucket = client, bucket

    def _read(self, key, identity, version, count, inputs, reused):
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=key)
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "NoSuchKey":
                return None
            raise
        with closing(response["Body"]) as body:
            if response["ContentLength"] > MAX_BYTES or response.get("VersionId") in (None, "", "null"):
                raise SourceIntegrityError("Invalid or unversioned shard")
            raw = body.read(MAX_BYTES + 1)
        checksum = hashlib.sha256(raw).hexdigest()
        if checksum != response["Metadata"].get("sha256") or len(raw) != response["ContentLength"]:
            raise SourceIntegrityError("Damaged checkpoint")
        execution, vectors = decode(raw, identity, version, count, inputs)
        return Receipt(key, checksum, response["VersionId"], count, reused, execution), vectors

    def segment(self, revision: UUID, entries, model, authorize, *, read_only=False):
        if not 1 <= len(entries) <= 16:
            raise ValueError("Expect one to sixteen paragraphs")
        authorize()
        texts = [item.text for item in entries]
        inputs = digest(texts)
        identity = digest([SCHEMA, str(revision), PROFILE, model.version, inputs,
                           [[str(p.block), *[str(a.statement.id) for a in p.anchors]] for p in entries]])
        key = f"embedding/v1/{identity}"
        args = (key, identity, model.version, len(entries), inputs)
        existing = self._read(*args, True)
        if existing or read_only:
            authorize()
            return existing
        authorize()
        vectors = model.encode(texts)
        raw = serialize(identity, vectors, model.version, model.executions[-1])
        decode(raw, identity, model.version, len(entries), inputs)
        checksum = hashlib.sha256(raw)
        authorize()
        raced = False
        try:
            self.client.put_object(
                Bucket=self.bucket, Key=key, Body=raw, ContentLength=len(raw), IfNoneMatch="*",
                ChecksumSHA256=b64encode(checksum.digest()).decode("ascii"),
                Metadata={"sha256": checksum.hexdigest()},
            )
        except ClientError as exc:
            if exc.response["ResponseMetadata"]["HTTPStatusCode"] != 412:
                raise
            raced = True
        saved = self._read(*args, raced)
        if not saved or (not raced and saved[0].sha256 != checksum.hexdigest()):
            raise SourceIntegrityError("Unconfirmed checkpoint")
        authorize()
        return saved


def resume_embeddings(reader, originals, revision_id, store, model, *, size=8, max_new=None):
    """Reconstruct a stable batch plan, validate each receipt and yield only complete segments."""
    if type(size) is not int or not 1 <= size <= 16 or (
            max_new is not None and (type(max_new) is not int or max_new < 0)):
        raise ValueError("Invalid batch limits")
    passages = approved_passages(reader, originals, revision_id)
    entries = list(passages.values())

    def authorize():
        recheck(reader, revision_id)

    created = 0
    for offset in range(0, len(entries), size):
        batch = entries[offset:offset+size]
        result = store.segment(revision_id, batch, model, authorize,
                               read_only=max_new is not None and created >= max_new)
        if result is not None:
            receipt, vectors = result
            created += int(not receipt.reused)
            yield receipt, dict(zip([p.number for p in batch], vectors, strict=True))
