import json
import os
from contextlib import ExitStack
from unittest.mock import patch
from uuid import uuid4

import psycopg
import pytest
from psycopg import errors
from qdrant_client import models
from redis.exceptions import ConnectionError as CacheUnavailable

from core.knowledge_model.knowledge import (
    AtomChange, Concept, Evidence, KnowledgeAtom, Modality, Origin, Proposition,
)
from core.knowledge_model.relations import (
    AtomReference, ConceptReference, Relationship, RelationshipChange, RelationshipType,
)
from core.knowledge_model.source import SourceStatement
from infrastructure.index_replay import local_indexes, replay
from infrastructure.postgresql.knowledge_repository import KnowledgeRepository
from infrastructure.postgresql.services import Service
from infrastructure.postgresql.source_repository import SourceRepository


@pytest.fixture
def index_factory():
    if not os.environ.get("ESKU_TEST_NEO4J_PORT"):
        pytest.skip("Configure disposable Neo4j, Qdrant and Redis to test index replay")

    def clean(indexes):
        indexes.graph.execute_query(
            "MATCH (n:EskuRecord {generation: $generation}) DETACH DELETE n",
            generation=str(indexes.generation), database_="neo4j",
        )
        if indexes.vectors.collection_exists(indexes.collection):
            indexes.vectors.delete_collection(indexes.collection)
        # Cache keys have a 5-minute TTL. Leave all other generations untouched.

    with ExitStack() as stack:
        def make():
            indexes = stack.enter_context(local_indexes(uuid4(), prefix="ESKU_TEST_"))
            stack.callback(clean, indexes)
            return indexes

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
    indexes = index_factory()
    with psycopg.connect(source_database, autocommit=True) as admin:
        ids = _seed(admin, document, source)
        dimensions = dict(admin.execute("SELECT concept_id, dimension FROM esku.concept_dimension"))
        canonical = (*ids, dimensions)
        restored = restore_database(source_database)
        _, indexer = service_factory(Service.INDEXER)
        _, restored_indexer = service_factory(Service.INDEXER, database=restored)

        assert replay(indexer, indexes, limit=3) == 3
        with patch.object(indexes.vectors, "upsert", side_effect=ConnectionError("Vector outage")):
            with pytest.raises(ConnectionError, match="Vector outage"):
                replay(indexer, indexes)
        assert admin.execute("SELECT count(*) FROM esku.projection_receipt").fetchone() == (3,)

        # Lose the PostgreSQL acknowledgment *after* the graph and vector commits.
        admin.execute(
            "ALTER TABLE esku.projection_receipt ADD CONSTRAINT reject_receipt CHECK (false) NOT VALID"
        )
        with pytest.raises(errors.CheckViolation):
            replay(indexer, indexes)
        admin.execute("ALTER TABLE esku.projection_receipt DROP CONSTRAINT reject_receipt")
        assert indexes.vectors.count(indexes.collection, exact=True).count == 1
        assert replay(indexer, indexes) == 3
        assert replay(indexer, indexes) == 0
        _inspect(indexes, canonical, source.revision.id)
        key = indexes.cache_key(ids[1][1])
        assert set(json.loads(indexes.cache.get(key))) == {str(ids[2]), str(ids[3])}
        assert 0 < indexes.cache.ttl(key) <= 300
        indexes.cache.delete(key)
        assert replay(indexer, indexes) == 0

        indexes.vectors.delete_collection(indexes.collection)
        with pytest.raises(RuntimeError, match="fresh generation"):
            replay(indexer, indexes)
        rebuilt = index_factory()
        with patch.object(rebuilt.cache, "set", side_effect=CacheUnavailable("Cache outage")):
            assert replay(restored_indexer, rebuilt) == 6
        _inspect(rebuilt, canonical, source.revision.id)
        rebuilt.graph.execute_query(
            "MATCH (n:EskuRecord {generation: $generation}) DETACH DELETE n",
            generation=str(rebuilt.generation), database_="neo4j",
        )
        with pytest.raises(RuntimeError, match="Missing graph generation"):
            replay(restored_indexer, rebuilt)


def test_late_commit_is_not_skipped(source_database, service_factory, index_factory):
    indexes = index_factory()
    _, indexer = service_factory(Service.INDEXER)
    with (
        psycopg.connect(source_database) as earlier,
        psycopg.connect(source_database, autocommit=True) as later,
    ):
        KnowledgeRepository(earlier).register_concept(Concept(key="example:early", name="Early"))
        KnowledgeRepository(later).register_concept(Concept(key="example:late", name="Late"))
        assert replay(indexer, indexes) == 1
        earlier.commit()
        assert replay(indexer, indexes) == 1
        assert replay(indexer, indexes) == 0
        assert later.execute("SELECT count(*) FROM esku.projection_receipt").fetchone() == (2,)


def test_relationship_reversal_replays_original_and_changed_direction(
    source_database, service_factory, index_factory, document, source,
):
    indexes = index_factory()
    _, indexer = service_factory(Service.INDEXER)
    actor, writer = service_factory(Service.KNOWLEDGE)
    with psycopg.connect(source_database, autocommit=True) as db:
        _, versions, _, target, relation_id = _seed(db, document, source)
    assert replay(indexer, indexes) == 6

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
    assert replay(indexer, indexes, limit=1) == 1
    assert replay(indexer, indexes) == 1
    assert replay(indexer, indexes) == 0
    rebuilt = index_factory()
    assert replay(indexer, rebuilt) == 8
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
