"""Run these functions only in the trusted, local index provisioning process."""

import base64
import hashlib
import hmac
import json
import secrets
import time
from uuid import UUID

from psycopg import Connection
from pydantic import SecretStr
from qdrant_client import QdrantClient, models
from redis import Redis


def assign_generation(admin: Connection, generation: UUID, principal: UUID) -> None:
    result = admin.execute(
        """INSERT INTO esku.projection_assignment (generation, principal_id)
           SELECT %s, principal_id FROM esku.service_identity
           WHERE service = 'indexer' AND principal_id = %s""",
        (generation, principal),
    )
    if result.rowcount != 1:
        raise PermissionError("A registered indexer is required")


def prepare_vectors(admin: QdrantClient, generation: UUID) -> None:
    admin.create_collection(
        collection_name=f"esku_membership_v1_{generation.hex}", vectors_config={},
        sparse_vectors_config={"concepts": models.SparseVectorParams()},
    )


def vector_token(secret: SecretStr, generation: UUID, *, lifetime: int = 900) -> SecretStr:
    """Issue a short-lived Qdrant HS256 grant for one pre-created collection."""
    key = secret.get_secret_value().encode()
    if len(key) < 32 or type(lifetime) is not int or not 0 < lifetime <= 3600:
        raise ValueError("Use a strong Qdrant key and a lifetime of at most one hour")

    def encode(value: bytes) -> bytes:
        return base64.urlsafe_b64encode(value).rstrip(b"=")

    claims = {
        "exp": int(time.time()) + lifetime,
        "access": [{"collection": f"esku_membership_v1_{generation.hex}", "access": "rw"}],
    }
    header = encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    data = header + b"." + encode(json.dumps(claims).encode())
    signature = encode(hmac.digest(key, data, "sha256"))
    return SecretStr((data + b"." + signature).decode("ascii"))


def provision_cache(admin: Redis, generation: UUID) -> SecretStr:
    """Use a dedicated Redis instance. Only SET is needed for replay."""
    username = f"esku_{generation.hex}"
    password = secrets.token_urlsafe(40)
    digest = hashlib.sha256(password.encode()).hexdigest()
    admin.execute_command(
        "ACL", "SETUSER", username, "reset", "on", f"#{digest}", "+set",
        f"%W~esku:membership:v1:{generation.hex}:*",
    )
    return SecretStr(password)
