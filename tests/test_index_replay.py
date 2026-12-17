import json
import os
import secrets
import select
import socket
import subprocess
import sys
import tempfile
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from ssl import create_default_context
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import psycopg
import pytest
from neo4j import GraphDatabase
from psycopg import errors, sql
from psycopg.conninfo import make_conninfo
from pydantic import SecretStr
from qdrant_client import QdrantClient, models
from qdrant_client.http.exceptions import UnexpectedResponse
from redis import Redis
from redis.exceptions import ConnectionError as CacheUnavailable
from redis.exceptions import NoPermissionError

from core.knowledge_model.knowledge import (
    AtomChange, Concept, Evidence, KnowledgeAtom, Modality, Origin, Proposition,
)
from core.knowledge_model.relations import (
    AtomReference, ConceptReference, Relationship, RelationshipChange, RelationshipType,
)
from core.knowledge_model.source import SourceStatement
from infrastructure.index_replay import local_indexes, replay
from infrastructure.index_setup import (
    assign_generation, prepare_vectors, provision_cache, vector_token,
)
from infrastructure.postgresql.knowledge_repository import KnowledgeRepository
from infrastructure.postgresql.services import Service
from infrastructure.postgresql.source_repository import SourceRepository


@pytest.fixture
def index_factory(source_database, service_factory, monkeypatch):
    if not os.environ.get("ESKU_TEST_NEO4J_PORT"):
        pytest.skip("Configure disposable Neo4j, Qdrant and Redis to test index replay")

    def env(key):
        return os.environ["ESKU_TEST_" + key]

    def stop(process):
        process.terminate()
        process.wait(timeout=10)
        process.stdout.close()

    def clean(rig):
        rig.graph.execute_query(
            "MATCH (n:EskuRecord {generation: $generation}) DETACH DELETE n",
            generation=str(rig.generation), database_="neo4j",
        )
        if rig.vectors.collection_exists(rig.collection):
            rig.vectors.delete_collection(rig.collection)
        rig.cache.acl_deluser(f"esku_{rig.generation.hex}")

    with ExitStack() as stack:
        directory = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        graph = stack.enter_context(GraphDatabase.driver(
            f"bolt://127.0.0.1:{env('NEO4J_PORT')}", auth=("neo4j", env("NEO4J_PASSWORD")),
        ))
        vectors = QdrantClient(
            host="127.0.0.1", port=int(env("QDRANT_PORT")), https=True,
            api_key=env("QDRANT_API_KEY"), verify=create_default_context(cafile=env("QDRANT_CA")),
            trust_env=False, check_compatibility=False,
        )
        stack.callback(vectors.close)
        cache = stack.enter_context(Redis(
            host="127.0.0.1", port=int(env("REDIS_PORT")), password=env("REDIS_PASSWORD"),
        ))

        cert = directory / "graph.pem"
        key = directory / "graph.key"
        subprocess.run([
            "openssl", "req", "-x509", "-nodes", "-newkey", "rsa:2048", "-days", "1",
            "-subj", "/CN=127.0.0.1", "-addext", "subjectAltName=IP:127.0.0.1",
            "-keyout", str(key), "-out", str(cert),
        ], check=True, stderr=subprocess.DEVNULL)

        def make(*, database=source_database):
            generation = uuid4()
            principal, indexer = service_factory(Service.INDEXER, database=database)
            _, reader = service_factory(Service.GRAPH_READER, database=database)
            with psycopg.connect(database) as admin:
                assign_generation(admin, generation, principal)
            graph_token = secrets.token_hex(32)
            process = subprocess.Popen(
                [sys.executable, "-m", "infrastructure.graph_writer", "--generation", str(generation),
                 "--port", "0"], stdout=subprocess.PIPE,
                env={"PATH": os.environ["PATH"], "ESKU_GRAPH_TOKEN": graph_token,
                     "ESKU_GRAPH_CERT": str(cert), "ESKU_GRAPH_KEY": str(key),
                     "ESKU_NEO4J_PORT": env("NEO4J_PORT"), "ESKU_NEO4J_PASSWORD": env("NEO4J_PASSWORD"),
                     "ESKU_GRAPH_READER_DSN": reader.dsn.get_secret_value()},
            )
            stack.callback(stop, process)
            if not select.select([process.stdout], [], [], 25)[0]:
                pytest.fail("Graph writer did not start")
            graph_port = process.stdout.readline().decode().strip()
            assert graph_port.isdigit()
            prepare_vectors(vectors, generation)
            token = vector_token(SecretStr(env("QDRANT_API_KEY")), generation)
            password = provision_cache(cache, generation)
            settings = {
                "INDEX_GENERATION": str(generation), "GRAPH_PORT": graph_port,
                "GRAPH_CA": str(cert), "GRAPH_TOKEN": graph_token,
                "QDRANT_TOKEN": token.get_secret_value(), "REDIS_PASSWORD": password.get_secret_value(),
                **{key: env(key) for key in ("QDRANT_PORT", "QDRANT_CA", "REDIS_PORT")},
            }
            with monkeypatch.context() as config:
                for name, value in settings.items():
                    config.setenv("ISOLATED_" + name, value)
                worker = stack.enter_context(local_indexes(generation, prefix="ISOLATED_"))
            rig = SimpleNamespace(worker=worker, indexer=indexer, generation=generation,
                                  collection=worker.collection, cache=cache, graph=graph,
                                  vectors=vectors, reader=reader)
            stack.callback(clean, rig)
            return rig

        yield make


def _seed(connection, document, source):
    sources = SourceRepository(connection)
    fragment = source.capture(0, 4)
    sources.register_text_source(document, source, (fragment,))
    statement = SourceStatement(revision_id=source.revision.id, fragment_id=fragment.id)
    sources.register_statement(statement)
    repo = KnowledgeRepository(connection)
    first = Concept(key="example:catalogue", name="Catalogue")
    second = Concept(key="example:inventory", name="Inventory")
    repo.register_concept(first)
    repo.register_concept(second)
    atom = KnowledgeAtom(
        key="example:entry", origin=Origin.ORIGINAL_SOURCE,
        proposition=Proposition(subject="Entry", predicate="exists", modality=Modality.DESCRIPTION),
        evidence=(Evidence(statement_id=statement.id),), concept_ids=(first.id,),
    )
    actor = uuid4()
    versions = [uuid4(), uuid4()]
    for index, membership in enumerate(((first.id,), (first.id, second.id))):
        repo.save_atom(
            atom.model_copy(update={"concept_ids": membership}),
            AtomChange(id=versions[index], actor_id=actor, expected_version=index, reason="Test fixture"),
        )
    relation = Relationship(
        key="example:inventory-link", source=AtomReference(atom_id=atom.id, version=1),
        target=ConceptReference(concept_id=second.id), relationship_type=RelationshipType.SUPPORTS,
        origin=Origin.ORIGINAL_SOURCE, evidence=atom.evidence,
    )
    repo.register_relationship(relation)
    repo.register_relationship(relation)
    return atom.id, versions, first.id, second.id, relation.id


def _inspect(indexes, canonical, revision):
    atom, versions, first, second, relation, dimensions = canonical
    records, _, _ = indexes.graph.execute_query(
        """MATCH (n:EskuRecord {generation: $generation})
           RETURN n.kind, n.uid, n.atom_id, n.version""",
        generation=str(indexes.generation), database_="neo4j",
    )
    nodes = [tuple(row) for row in records]
    assert len(nodes) == 5
    assert set(nodes) == {
        ("revision", str(revision), None, None),
        ("concept", str(first), None, None),
        ("concept", str(second), None, None),
        ("atom", str(versions[0]), str(atom), 1),
        ("atom", str(versions[1]), str(atom), 2),
    }
    edges, _, _ = indexes.graph.execute_query(
        """MATCH (n:EskuRecord {generation: $generation})-[e]->(m)
           RETURN n.uid, type(e), e.uid, e.relationship_type, m.uid, m.generation""",
        generation=str(indexes.generation), database_="neo4j",
    )
    assert len(edges) == 6
    assert all(row["m.generation"] == str(indexes.generation) for row in edges)
    assert {tuple(row)[:-1] for row in edges} == {
        (str(versions[0]), "ABOUT", None, None, str(first)),
        (str(versions[1]), "ABOUT", None, None, str(first)),
        (str(versions[1]), "ABOUT", None, None, str(second)),
        (str(versions[0]), "EVIDENCE_REVISION", None, None, str(revision)),
        (str(versions[1]), "EVIDENCE_REVISION", None, None, str(revision)),
        (str(versions[0]), "RELATION", str(relation), "SUPPORTS", str(second)),
    }
    points, more = indexes.vectors.scroll(indexes.collection, with_payload=True, with_vectors=True)
    assert more is None and len(points) == 2
    by_id = {point.id: point for point in points}
    for index, members in enumerate(((first,), (first, second))):
        point = by_id[str(versions[index])]
        assert point.payload == {"atom_id": str(atom), "version": index + 1}
        assert point.vector["concepts"].indices == sorted(dimensions[key] for key in members)
        assert point.vector["concepts"].values == [1.0] * len(members)
    matches = indexes.vectors.query_points(
        indexes.collection, using="concepts",
        query=models.SparseVector(indices=[dimensions[second]], values=[1.0]),
    ).points
    assert [match.id for match in matches] == [str(versions[1])]


def test_projection_upgrade_backfills_old_versions(create_database, source_migrations, document, source):
    with psycopg.connect(create_database(), autocommit=True) as connection:
        for step in source_migrations[:5]:
            connection.execute(step)
        _seed(connection, document, source)
        for step in source_migrations[5:]:
            connection.execute(step)
        assert connection.execute("SELECT count(*) FROM esku.projection_event").fetchone() == (6,)
        assert connection.execute(
            "SELECT cardinality(dimensions) FROM esku.projection_event "
            "WHERE atom_version IS NOT NULL ORDER BY atom_version"
        ).fetchall() == [(1,), (2,)]


def test_indexer_has_only_projection_access(source_database, service_factory, document, source):
    _, indexer = service_factory(Service.INDEXER)
    with psycopg.connect(source_database, autocommit=True) as connection:
        _seed(connection, document, source)
    with indexer.connect(Service.INDEXER) as connection:
        result = connection.execute("SELECT * FROM esku.projection_event")
        assert len(result.fetchall()) == 6
        assert not {"record", "snapshot", "actor_id", "text", "reason"} & {
            description.name for description in result.description
        }
        for query in (
            "SELECT * FROM esku.atom_event", "SELECT * FROM esku.source_revision",
            "SELECT * FROM esku.original_read_grant", "SELECT * FROM esku.outbox_event",
            "DELETE FROM esku.projection_receipt", "UPDATE esku.concept_dimension SET dimension=DEFAULT",
        ):
            with pytest.raises(errors.InsufficientPrivilege):
                connection.execute(query)


def test_replay_recovers_failed_writes_and_rebuilds_from_backup(
    source_database, restore_database, service_factory, index_factory, document, source,
):
    with psycopg.connect(source_database, autocommit=True) as admin:
        ids = _seed(admin, document, source)
        dimensions = dict(admin.execute("SELECT concept_id, dimension FROM esku.concept_dimension"))
        canonical = (*ids, dimensions)
        restored = restore_database(source_database)
        indexes = index_factory()
        indexer = indexes.indexer

        assert replay(indexer, indexes.worker, limit=3) == 3
        with patch.object(indexes.worker.vectors, "upsert", side_effect=ConnectionError("Vector outage")):
            with pytest.raises(ConnectionError, match="Vector outage"):
                replay(indexer, indexes.worker)
        assert admin.execute("SELECT count(*) FROM esku.projection_receipt").fetchone() == (3,)

        # Lose the PostgreSQL acknowledgment *after* the graph and vector commits.
        admin.execute(
            "ALTER TABLE esku.projection_receipt ADD CONSTRAINT reject_receipt CHECK (false) NOT VALID"
        )
        with pytest.raises(errors.CheckViolation):
            replay(indexer, indexes.worker)
        admin.execute("ALTER TABLE esku.projection_receipt DROP CONSTRAINT reject_receipt")
        assert indexes.vectors.count(indexes.collection, exact=True).count == 1
        assert replay(indexer, indexes.worker) == 3
        assert replay(indexer, indexes.worker) == 0
        _inspect(indexes, canonical, source.revision.id)
        key = indexes.worker.cache_key(ids[1][1])
        assert set(json.loads(indexes.cache.get(key))) == {str(ids[2]), str(ids[3])}
        assert 0 < indexes.cache.ttl(key) <= 300
        indexes.cache.delete(key)
        assert replay(indexer, indexes.worker) == 0

        indexes.vectors.delete_collection(indexes.collection)
        with pytest.raises(RuntimeError, match="fresh generation"):
            replay(indexer, indexes.worker)
        rebuilt = index_factory(database=restored)
        with patch.object(rebuilt.worker.cache, "set", side_effect=CacheUnavailable("Cache outage")):
            assert replay(rebuilt.indexer, rebuilt.worker) == 6
        _inspect(rebuilt, canonical, source.revision.id)
        rebuilt.graph.execute_query(
            "MATCH (n:EskuRecord {generation: $generation}) DETACH DELETE n",
            generation=str(rebuilt.generation), database_="neo4j",
        )
        with pytest.raises(RuntimeError, match="Missing graph generation"):
            replay(rebuilt.indexer, rebuilt.worker)


def test_late_commit_is_not_skipped(source_database, service_factory, index_factory):
    indexes = index_factory()
    indexer = indexes.indexer
    with (
        psycopg.connect(source_database) as earlier,
        psycopg.connect(source_database, autocommit=True) as later,
    ):
        KnowledgeRepository(earlier).register_concept(Concept(key="example:early", name="Early"))
        KnowledgeRepository(later).register_concept(Concept(key="example:late", name="Late"))
        assert replay(indexer, indexes.worker) == 1
        earlier.commit()
        assert replay(indexer, indexes.worker) == 1
        assert replay(indexer, indexes.worker) == 0
        assert later.execute("SELECT count(*) FROM esku.projection_receipt").fetchone() == (2,)


def test_relationship_reversal_replays_original_and_changed_direction(
    source_database, service_factory, index_factory, document, source,
):
    indexes = index_factory()
    indexer = indexes.indexer
    actor, writer = service_factory(Service.KNOWLEDGE)
    with psycopg.connect(source_database, autocommit=True) as db:
        _, versions, _, target, relation_id = _seed(db, document, source)
    assert replay(indexer, indexes.worker) == 6

    with writer.connect(Service.KNOWLEDGE) as db:
        repo = KnowledgeRepository(db)
        original = repo.get_relationship(relation_id)
        second = original.model_copy(update={
            "source": original.target, "target": original.source, "version": 2,
            "relationship_type": RelationshipType.REFERENCES,
        })
        repo.save_relationship(second, RelationshipChange(
            id=uuid4(), expected_version=1, actor_id=actor, reason="Recheck direction",
        ))
        restored = repo.restore_relationship(original.key, 1, RelationshipChange(
            id=uuid4(), expected_version=2, actor_id=actor, reason="Restore after review",
        ))
    assert replay(indexer, indexes.worker, limit=1) == 1
    assert replay(indexer, indexes.worker) == 1
    assert replay(indexer, indexes.worker) == 0
    rebuilt = index_factory()
    assert replay(rebuilt.indexer, rebuilt.worker) == 8
    for index in (indexes, rebuilt):
        edges, _, _ = index.graph.execute_query(
            """MATCH (s:EskuRecord {generation: $generation})-[e:RELATION]->(t)
               RETURN s.uid, e.uid, e.version, e.relationship_type, t.uid ORDER BY e.version""",
            generation=str(index.generation), database_="neo4j",
        )
        assert [tuple(row) for row in edges] == [
            (str(versions[0]), str(original.id), 1, "SUPPORTS", str(target)),
            (str(target), str(second.id), 2, "REFERENCES", str(versions[0])),
            (str(versions[0]), str(restored.id), 3, "SUPPORTS", str(target)),
        ]
        assert index.vectors.count(index.collection, exact=True).count == 2


def test_isolation_of_replay_credentials(index_factory, source_database):
    one, two = index_factory(), index_factory()
    item = uuid4()
    cache = one.worker.cache
    key = one.worker.cache_key(item)
    assert cache.set(key, "cache test", ex=30)
    for operation in (
        lambda: cache.get(key),
        lambda: cache.set(two.worker.cache_key(item), "wrong", ex=30),
        lambda: cache.delete(key),
        lambda: cache.config_get("save"),
        lambda: cache.acl_whoami(),
    ):
        with pytest.raises(NoPermissionError):
            operation()
    assert one.cache.get(key) == b"cache test"
    assert one.cache.get(two.worker.cache_key(item)) is None
    vectors = one.worker.vectors
    for operation in (
        lambda: vectors.count(two.collection),
        lambda: vectors.upsert(two.collection, points=[models.PointStruct(
            id=str(item), vector={"concepts": models.SparseVector(indices=[2], values=[1.0])},
        )]),
        lambda: vectors.delete_collection(one.collection),
        lambda: vectors.create_collection("unassigned_" + item.hex, vectors_config={}),
    ):
        with pytest.raises(UnexpectedResponse) as exc:
            operation()
        assert exc.value.status_code in (401, 403)
    assert two.vectors.count(two.collection).count == 0
    with pytest.raises(PermissionError, match="assignment"):
        replay(one.indexer, two.worker)
    with one.reader.connect(Service.GRAPH_READER) as db:
        for table in ("projection_assignment", "projection_receipt", "source_revision", "atom_event"):
            with pytest.raises(errors.InsufficientPrivilege):
                db.execute(f"SELECT * FROM esku.{table}")
    with psycopg.connect(source_database, autocommit=True) as admin:
        KnowledgeRepository(admin).register_concept(Concept(key="test:local", name="Local"))
        event_id = admin.execute("SELECT id FROM esku.projection_event").fetchone()[0]
    with one.indexer.connect(Service.INDEXER) as db:
        with pytest.raises(errors.InsufficientPrivilege):
            db.execute("INSERT INTO esku.projection_receipt (generation, event_id) VALUES (%s,%s)",
                       (two.generation, event_id))
    assert replay(two.indexer, two.worker) == 1
    with one.indexer.connect(Service.INDEXER) as db:
        assert db.execute("SELECT * FROM esku.projection_receipt").fetchall() == []


def test_graph_writer_rejects_arbitrary_queries_and_wrong_scope(index_factory):
    rig = index_factory()
    client = rig.worker.graph
    assert not client.has_records()
    with pytest.raises(PermissionError):
        replace(client, generation=uuid4()).has_records()
    with pytest.raises(PermissionError):
        client.apply(987654321)
    with socket.create_connection(("127.0.0.1", client.port), timeout=4) as sock:
        with client.tls.wrap_socket(sock, server_hostname="127.0.0.1") as connection:
            connection.sendall(b"SHOW USERS".ljust(56, b" "))
            assert connection.recv(1) == b"D"
    assert not client.has_records()
    with pytest.raises(PermissionError):
        replace(client, credential=SecretStr(secrets.token_hex(32))).has_records()


def test_legacy_indexer_needs_an_explicit_assignment(create_database, source_migrations):
    dsn = create_database()
    generation = uuid4()
    principal = uuid4()
    with psycopg.connect(dsn, autocommit=True) as admin:
        for migration in source_migrations[:8]:
            admin.execute(migration)
        KnowledgeRepository(admin).register_concept(Concept(key="test:pre", name="Previous"))
        event_id = admin.execute("SELECT id FROM esku.projection_event").fetchone()[0]
        admin.execute(
            "INSERT INTO esku.projection_receipt (generation, event_id) VALUES (%s, %s)",
            (generation, event_id),
        )
        # Reproduce the old login and its exact permissions before running migration 0009.
        user = "esku_legacy_" + uuid4().hex
        role = sql.Identifier(user)
        password = SecretStr(secrets.token_urlsafe(40))
        verifier = admin.pgconn.encrypt_password(password.get_secret_value().encode(), user.encode(), b"scram-sha-256")
        admin.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(role, sql.Literal(verifier.decode())))
        try:
            admin.execute("INSERT INTO esku.service_identity VALUES (%s, %s, 'indexer')", (user, principal))
            for grant in (
                "USAGE ON SCHEMA esku", "EXECUTE ON FUNCTION esku.current_service()",
                "SELECT ON esku.projection_event", "SELECT, INSERT (generation, event_id) ON esku.projection_receipt",
            ):
                admin.execute(sql.SQL("GRANT " + grant + " TO {}").format(role))
            for migration in source_migrations[8:]:
                admin.execute(migration)
            with psycopg.connect(make_conninfo(
                dsn, user=user, password=password.get_secret_value(),
            ), autocommit=True) as indexer:
                query = "SELECT generation, event_id FROM esku.projection_receipt"
                assert indexer.execute(query).fetchall() == []
                assign_generation(admin, generation, principal)
                assert indexer.execute(query).fetchall() == [(generation, event_id)]
                admin.execute("DELETE FROM esku.projection_assignment WHERE generation = %s", (generation,))
                assert indexer.execute(query).fetchall() == []
                assert admin.execute(query).fetchall() == [(generation, event_id)]
        finally:
            admin.execute(sql.SQL("DROP OWNED BY {}").format(role))
            admin.execute(sql.SQL("DROP ROLE {}").format(role))
