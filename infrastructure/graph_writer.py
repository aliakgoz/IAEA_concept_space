"""Private Neo4j writer. Only event numbers and a generation can cross the authenticated loopback channel."""

import argparse
import hmac
import os
import socket
import socketserver
import ssl
import struct
import sys
from dataclasses import dataclass
from uuid import UUID

from neo4j import Driver, GraphDatabase
from psycopg.rows import class_row
from pydantic import SecretStr

from infrastructure.postgresql.services import Service, ServiceDatabase

_REQUEST = struct.Struct("!32s16sq")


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


@dataclass(frozen=True)
class GraphClient:
    port: int
    generation: UUID
    credential: SecretStr
    tls: ssl.SSLContext

    def _request(self, event_id: int) -> bool:
        key = bytes.fromhex(self.credential.get_secret_value())
        if len(key) != 32:
            raise ValueError("Invalid graph credential")
        with socket.create_connection(("127.0.0.1", self.port), timeout=12) as raw:
            with self.tls.wrap_socket(raw, server_hostname="127.0.0.1") as connection:
                connection.sendall(_REQUEST.pack(key, self.generation.bytes, event_id))
                result = connection.recv(1)
        if result == b"D":
            raise PermissionError("Graph request rejected")
        if result not in (b"Y", b"N"):
            raise ConnectionError("Graph delivery failed")
        return result == b"Y"

    def has_records(self) -> bool:
        return self._request(0)

    def apply(self, event_id: int) -> None:
        if event_id <= 0 or not self._request(event_id):
            raise ValueError("Expected a committed projection event")


@dataclass(frozen=True)
class _Writer:
    graph: Driver
    database: ServiceDatabase
    generation: UUID
    credential: SecretStr

    def process(self, message: bytes) -> bytes:
        if len(message) != _REQUEST.size:
            return b"D"
        key, generation, event_id = _REQUEST.unpack(message)
        if not hmac.compare_digest(key.hex(), self.credential.get_secret_value()):
            return b"D"
        if generation != self.generation.bytes or event_id < 0:
            return b"D"
        if event_id == 0:
            rows, _, _ = self.graph.execute_query(
                "MATCH (n:EskuRecord {generation: $generation}) RETURN n.uid LIMIT 1",
                generation=str(self.generation), database_="neo4j",
            )
            return b"Y" if rows else b"N"
        with self.database.connect(Service.GRAPH_READER) as db:
            with db.cursor(row_factory=class_row(ProjectionEvent)) as cursor:
                event = cursor.execute(
                    "SELECT * FROM esku.projection_event WHERE id = %s", (event_id,)
                ).fetchone()
        if event is None:
            return b"D"
        self.write_graph(event)
        return b"Y"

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


class _Handler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        self.request.settimeout(3)
        with self.server.tls.wrap_socket(self.request, server_side=True) as connection:
            # Each connection accepts one fixed-size request. No query text or record payload.
            data = connection.recv(_REQUEST.size)
            while 0 < len(data) < _REQUEST.size:
                chunk = connection.recv(_REQUEST.size - len(data))
                if not chunk:
                    return
                data += chunk
            connection.sendall(self.server.writer.process(data))


class GraphServer(socketserver.TCPServer):
    def __init__(self, port: int, writer: _Writer, tls: ssl.SSLContext):
        self.writer = writer
        self.tls = tls
        super().__init__(("127.0.0.1", port), _Handler)

    def handle_error(self, request, client_address):
        # No DSNs, database errors or payloads on the wire or in the logs.
        print("Graph request failed", file=sys.stderr, flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve a single private projection generation")
    parser.add_argument("--generation", required=True, type=UUID)
    parser.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    credential = SecretStr(os.environ["ESKU_GRAPH_TOKEN"])
    if len(credential.get_secret_value()) != 64 or len(bytes.fromhex(credential.get_secret_value())) != 32:
        parser.error("Expected a 32-byte hexadecimal graph credential")
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(os.environ["ESKU_GRAPH_CERT"], os.environ["ESKU_GRAPH_KEY"])
    database = ServiceDatabase(SecretStr(os.environ["ESKU_GRAPH_READER_DSN"]))
    with database.connect(Service.GRAPH_READER):
        pass
    port = int(os.environ["ESKU_NEO4J_PORT"])
    with GraphDatabase.driver(
        f"bolt://127.0.0.1:{port}", auth=("neo4j", os.environ["ESKU_NEO4J_PASSWORD"]),
        connection_timeout=5,
    ) as graph:
        graph.verify_connectivity()
        writer = _Writer(graph, database, args.generation, credential)
        with GraphServer(args.port, writer, tls) as server:
            print(server.server_address[1], flush=True)
            server.serve_forever()


if __name__ == "__main__":
    main()
