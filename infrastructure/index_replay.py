"""Rebuild internal graph and sparse concept membership indexes from the PostgreSQL outbox."""

import argparse
import json
import logging
import os
from contextlib import contextmanager
from dataclasses import dataclass
from importlib.metadata import version
from ssl import create_default_context
from typing import Iterator
from uuid import UUID

from neo4j import Driver, GraphDatabase
from psycopg import Connection
from psycopg.rows import class_row
from pydantic import SecretStr
from qdrant_client import QdrantClient, models
from qdrant_client.common.version_check import is_compatible
from redis import Redis, RedisError

from infrastructure.postgresql.services import Service, ServiceDatabase

_LOG = logging.getLogger(__name__)
_MEMBERSHIP = "concepts"


@dataclass(frozen=True)
class ProjectionEvent:
    id: int
    event_type: str
    revision_id: UUID | None
    concept_id: UUID | None
    atom_event_id: UUID | None
    atom_id: UUID | None
    atom_version: int | None
    concepts: list[UUID]
    dimensions: list[int]
    revisions: list[UUID]
    relationship_id: UUID | None
    relationship_version: int | None
    relationship_type: str | None
    source_kind: str | None
    source_id: UUID | None
    target_kind: str | None
    target_id: UUID | None


class LocalIndexes:
    """Use dedicated, private stores. No user-facing queries run on these clients."""

    def __init__(self, graph: Driver, vectors: QdrantClient, cache: Redis, generation: UUID):
        self.graph = graph
        self.vectors = vectors
        self.cache = cache
        self.generation = generation
        self.collection = f"esku_membership_v1_{generation.hex}"

    def prepare(self, *, resumed: bool) -> None:
        if not self.vectors.collection_exists(self.collection):
            if resumed:
                raise RuntimeError("Missing vector collection. Rebuild with a fresh generation")
            self.vectors.create_collection(
                self.collection, vectors_config={},
                sparse_vectors_config={_MEMBERSHIP: models.SparseVectorParams()},
            )
        if resumed:
            rows, _, _ = self.graph.execute_query(
                "MATCH (n:EskuRecord {generation: $generation}) RETURN n.uid LIMIT 1",
                generation=str(self.generation), database_="neo4j",
            )
            if not rows:
                raise RuntimeError("Missing graph generation. Rebuild with a fresh generation")

    def write_graph(self, event: ProjectionEvent) -> None:
        if event.event_type == "knowledge_atom_changed":
            query = """
                MERGE (a:EskuRecord {generation: $generation, kind: 'atom', uid: $uid})
                SET a.atom_id = $atom, a.version = $version
                FOREACH (cid IN $concepts |
                    MERGE (c:EskuRecord {generation: $generation, kind: 'concept', uid: cid})
                    MERGE (a)-[:ABOUT]->(c))
                FOREACH (rid IN $revisions |
                    MERGE (r:EskuRecord {generation: $generation, kind: 'revision', uid: rid})
                    MERGE (a)-[:EVIDENCE_REVISION]->(r))
            """
            params = {
                "uid": str(event.atom_event_id), "atom": str(event.atom_id),
                "version": event.atom_version, "concepts": list(map(str, event.concepts)),
                "revisions": list(map(str, event.revisions)),
            }
        elif event.event_type == "relationship_registered":
            query = """
                MERGE (s:EskuRecord {generation: $generation, kind: $src_kind, uid: $src})
                MERGE (t:EskuRecord {generation: $generation, kind: $dst_kind, uid: $dst})
                MERGE (s)-[e:RELATION {uid: $uid}]->(t)
                SET e.relationship_type = $rel, e.version = $version
            """
            params = {
                "src_kind": event.source_kind, "src": str(event.source_id),
                "dst_kind": event.target_kind, "dst": str(event.target_id),
                "uid": str(event.relationship_id), "rel": event.relationship_type,
                "version": event.relationship_version,
            }
        elif event.event_type in ("source_revision_registered", "concept_registered"):
            query = "MERGE (:EskuRecord {generation: $generation, kind: $kind, uid: $uid})"
            params = {
                "kind": "revision" if event.revision_id else "concept",
                "uid": str(event.revision_id or event.concept_id),
            }
        else:
            raise ValueError("Unknown outbox event type")
        self.graph.execute_query(
            query, parameters_={**params, "generation": str(self.generation)}, database_="neo4j",
        )

    def write_vector(self, event: ProjectionEvent) -> None:
        if len(event.dimensions) != len(event.concepts):
            raise ValueError("A concept has no canonical dimension")
        if not event.dimensions:
            return
        # One nonzero coordinate per explicit link. No text, model output or map coordinates.
        membership = models.SparseVector(
            indices=sorted(event.dimensions), values=[1.0] * len(event.dimensions)
        )
        result = self.vectors.upsert(
            collection_name=self.collection, wait=True,
            points=[models.PointStruct(
                id=str(event.atom_event_id), vector={_MEMBERSHIP: membership},
                payload={"atom_id": str(event.atom_id), "version": event.atom_version},
            )],
        )
        if result.status != models.UpdateStatus.COMPLETED:
            raise RuntimeError("Vector update did not complete")

    def cache_key(self, atom_event_id: UUID) -> str:
        return f"esku:membership:v1:{self.generation.hex}:{atom_event_id.hex}"

    def warm_cache(self, event: ProjectionEvent) -> None:
        if event.atom_event_id is None:
            return
        try:
            self.cache.set(
                self.cache_key(event.atom_event_id), json.dumps(list(map(str, event.concepts))), ex=300
            )
        except RedisError:
            _LOG.warning("Membership cache unavailable for event %d", event.id)


def _next_event(connection: Connection, generation: UUID, after: int) -> ProjectionEvent | None:
    with connection.cursor(row_factory=class_row(ProjectionEvent)) as cursor:
        cursor.execute(
            """
            SELECT e.* FROM esku.projection_event e
            WHERE e.id > %s AND NOT EXISTS (
                SELECT 1 FROM esku.projection_receipt receipt
                WHERE receipt.generation = %s AND receipt.event_id = e.id
            ) ORDER BY e.id LIMIT 1
            """,
            (after, generation),
        )
        return cursor.fetchone()


def replay(database: ServiceDatabase, indexes: LocalIndexes, *, limit: int = 100) -> int:
    """Commit one receipt after both writes. Every new pass also checks late commits."""
    if limit < 1:
        raise ValueError("The batch limit must be positive")
    delivered = 0
    after = 0
    with database.connect(Service.INDEXER) as connection:
        while delivered < limit:
            with connection.transaction():
                connection.execute(
                    "SELECT pg_advisory_xact_lock(hashtextextended(%s, 2))", (str(indexes.generation),)
                )
                if delivered == 0:
                    (resumed,) = connection.execute(
                        "SELECT EXISTS (SELECT 1 FROM esku.projection_receipt WHERE generation = %s)",
                        (indexes.generation,),
                    ).fetchone()
                    indexes.prepare(resumed=resumed)
                event = _next_event(connection, indexes.generation, after)
                if event is None:
                    break
                indexes.write_graph(event)
                indexes.write_vector(event)
                connection.execute(
                    "INSERT INTO esku.projection_receipt (generation, event_id) VALUES (%s, %s)",
                    (indexes.generation, event.id),
                )
            indexes.warm_cache(event)
            after = event.id
            delivered += 1
    return delivered


@contextmanager
def local_indexes(generation: UUID, *, prefix: str = "ESKU_") -> Iterator[LocalIndexes]:
    """Open local, authenticated clients from private configuration."""
    def setting(name: str) -> str:
        value = os.environ.get(prefix + name)
        if not value:
            raise ValueError(f"Missing {prefix}{name}")
        return value

    def port(name: str) -> int:
        value = int(setting(name))
        if not 1 <= value <= 65535:
            raise ValueError(f"Invalid {name}")
        return value

    with (
        GraphDatabase.driver(
            f"bolt://127.0.0.1:{port('NEO4J_PORT')}",
            auth=("neo4j", setting("NEO4J_PASSWORD")), connection_timeout=5,
        ) as graph,
        Redis(host="127.0.0.1", port=port("REDIS_PORT"), password=setting("REDIS_PASSWORD"),
              socket_timeout=2, socket_connect_timeout=2) as cache,
    ):
        vectors = QdrantClient(
            host="127.0.0.1", port=port("QDRANT_PORT"), https=True, api_key=setting("QDRANT_API_KEY"),
            verify=create_default_context(cafile=setting("QDRANT_CA")), timeout=10, trust_env=False,
            check_compatibility=False,
        )
        try:
            # Use the same authenticated TLS client for compatibility and all subsequent calls.
            if not is_compatible(version("qdrant-client"), vectors.info().version):
                raise RuntimeError("Incompatible Qdrant server and client versions")
            yield LocalIndexes(graph, vectors, cache, generation)
        finally:
            vectors.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay a bounded batch into private local indexes")
    parser.add_argument("--generation", type=UUID, required=True)
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args()
    database = ServiceDatabase(SecretStr(os.environ["ESKU_INDEXER_DSN"]))
    with local_indexes(args.generation) as indexes:
        delivered = replay(database, indexes, limit=args.limit)
    print(json.dumps({"generation": str(args.generation), "delivered": delivered}))


if __name__ == "__main__":
    main()
