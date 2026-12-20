"""Wire format shared by the compute process and controller. No database or S3 dependencies."""

import json
from struct import pack, unpack_from

import numpy as np

from core.knowledge_model.execution import ModelExecution
from core.knowledge_model.source import SourceIntegrityError
from infrastructure.bge import MAX_TOKENS, Representation

SCHEMA = "embedding-shard/1"
MAX_BYTES = 36 * 1024**2


def serialize(identity, rows, version, execution):
    manifest = dict(identity=identity, version=version, schema=SCHEMA,
                    execution=execution.model_dump(mode="json"), rows=[])
    arrays = []
    for vector in rows:
        if (vector.version != version or vector.dense.shape != (1024,)
                or vector.tokens.shape != (len(vector.tokens), 1024)
                or not 0 < len(vector.tokens) < MAX_TOKENS
                or vector.dense.dtype != np.float32 or vector.tokens.dtype != np.float32):
            raise SourceIntegrityError("Wrong embedding profile")
        manifest["rows"].append([len(vector.tokens), sorted(vector.sparse.items())])
        arrays.extend(v.astype("<f4", copy=False).tobytes() for v in (vector.dense, vector.tokens))
    header = json.dumps(manifest, allow_nan=False, separators=(",", ":")).encode()
    return pack("<I", len(header)) + header + b"".join(arrays)


def decode(raw, identity, version, count, inputs):
    if not 1 <= count <= 16 or not 4 <= len(raw) <= MAX_BYTES:
        raise SourceIntegrityError("Invalid shard length")
    offset = 4 + unpack_from("<I", raw)[0]
    if not 4 < offset <= min(len(raw), 1024**2):
        raise SourceIntegrityError("Invalid shard header")
    manifest = json.loads(raw[4:offset])
    execution = ModelExecution.model_validate_json(json.dumps(manifest["execution"]))
    if (manifest["identity"] != identity or manifest["schema"] != SCHEMA
            or manifest["version"] != version or len(manifest["rows"]) != count
            or execution.configuration_version != version or execution.input_refs != (inputs,)
            or execution.outcome.value != "succeeded"):
        raise SourceIntegrityError("Mismatched shard")
    rows = []
    for length, weights in manifest["rows"]:
        if (type(length) is not int or not 0 < length < MAX_TOKENS or not weights
                or len(weights) > MAX_TOKENS or len(dict(weights)) != len(weights)
                or any(type(t) is not int or t < 4 or not np.isfinite(w) or w <= 0 for t, w in weights)):
            raise SourceIntegrityError("Invalid representation")
        size = (1 + length) * 1024
        if offset + size * 4 > len(raw):
            raise SourceIntegrityError("Truncated representation")
        values = np.frombuffer(raw, "<f4", size, offset).reshape(-1, 1024)
        if not np.allclose(np.linalg.norm(values, axis=1), 1, atol=1e-5):
            raise SourceIntegrityError("Invalid vector norm")
        rows.append(Representation(version, values[0], dict(weights), values[1:]))
        offset += size * 4
    if offset != len(raw):
        raise SourceIntegrityError("Trailing data")
    return execution, rows
