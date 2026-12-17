"""Persist canonical knowledge and its PostgreSQL history."""

from collections.abc import Sequence
from uuid import UUID

from psycopg import Connection
from psycopg.rows import class_row
from psycopg.types.json import Jsonb

from core.knowledge_model.execution import ModelExecution
from core.knowledge_model.knowledge import AtomChange, AtomEvent, AtomVersion, Concept, KnowledgeAtom
from core.knowledge_model.relations import (
    AtomReference, Inference, Relationship, RelationshipChange, RelationshipEvent,
)
from core.knowledge_model.source import SourceIntegrityError
from core.knowledge_model.spatial import SpatialMap, SpatialRepresentation
from infrastructure.postgresql.records import insert_record, read_record

_EVENT_SELECT = """
    SELECT id, atom_id, before_version, after_version, restored_from_version,
           actor_id, reason, recorded_at
    FROM esku.atom_event
"""

_RELATIONSHIP_HISTORY = """
    SELECT id AS version_id, relationship_key, change_id, before_version, version AS after_version,
           restored_from_version, actor_id, actor_login, change_reason AS reason, recorded_at
    FROM esku.relationship
"""


class RelationshipConflictError(ValueError):
    """An edit conflicts with a stored relationship version or request."""


class AtomConflictError(ValueError):
    """An atom change conflicts with its identity, expected version or request ID."""


class KnowledgeRepository:
    """Write and read source-backed records through a trusted database connection."""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def register_concept(self, concept: Concept) -> None:
        insert_record(self._connection, "concept", concept)

    def get_concept(self, concept_id: UUID) -> Concept | None:
        return read_record(self._connection, "concept", Concept, concept_id)

    def register_model_execution(self, execution: ModelExecution) -> None:
        execution = ModelExecution.model_validate_json(execution.model_dump_json())
        insert_record(self._connection, "model_execution", execution)

    def get_model_execution(self, execution_id: UUID) -> ModelExecution | None:
        return read_record(self._connection, "model_execution", ModelExecution, execution_id)

    def register_relationship(self, relationship: Relationship) -> None:
        """Register a source version. Use save_relationship for an attributed edit."""
        relationship = Relationship.model_validate_json(relationship.model_dump_json())
        with self._connection.transaction():
            if insert_record(self._connection, "relationship", relationship):
                self._insert_relationship_evidence(relationship)

    def _insert_relationship_evidence(self, relationship: Relationship) -> None:
        with self._connection.cursor() as cursor:
            cursor.executemany(
                """
                INSERT INTO esku.relationship_evidence (relationship_id, statement_id, role)
                VALUES (%s, %s, %s)
                """,
                [(relationship.id, item.statement_id, item.role.value) for item in relationship.evidence],
            )

    def get_relationship(self, relationship_version_id: UUID) -> Relationship | None:
        return read_record(self._connection, "relationship", Relationship, relationship_version_id)

    def relationship_version(self, key: str, version: int | None = None) -> Relationship | None:
        """Resolve an explicit version or the newest snapshot, never a redirected inference."""
        row = self._connection.execute(
            """
            SELECT id FROM esku.relationship
            WHERE relationship_key = %s AND (%s::bigint IS NULL OR version = %s)
            ORDER BY version DESC LIMIT 1
            """,
            (key, version, version),
        ).fetchone()
        return self.get_relationship(row[0]) if row else None

    def relationship_event(self, version_id: UUID) -> RelationshipEvent | None:
        with self._connection.cursor(row_factory=class_row(RelationshipEvent)) as cursor:
            return cursor.execute(_RELATIONSHIP_HISTORY + " WHERE id = %s", (version_id,)).fetchone()

    def relationship_history(self, key: str) -> tuple[RelationshipEvent, ...]:
        with self._connection.cursor(row_factory=class_row(RelationshipEvent)) as cursor:
            cursor.execute(_RELATIONSHIP_HISTORY + " WHERE relationship_key = %s ORDER BY version", (key,))
            return tuple(cursor.fetchall())

    def save_relationship(self, relationship: Relationship, change: RelationshipChange) -> Relationship:
        """Append a new immutable version with an explicit expected predecessor."""
        relationship = Relationship.model_validate_json(relationship.model_dump_json())
        return self._write_relationship(relationship, change, restored_from=None)

    def restore_relationship(self, key: str, version: int, change: RelationshipChange) -> Relationship:
        """Copy an older snapshot to the next version. Keep all existing dependencies."""
        if not 0 < version < change.expected_version:
            raise RelationshipConflictError("Select an earlier relationship version to restore")
        prior = self.relationship_version(key, version)
        if prior is None:
            raise RelationshipConflictError("The version to restore does not exist")
        copy = prior.model_copy(update={"version": change.expected_version + 1})
        return self._write_relationship(copy, change, restored_from=version)

    def _write_relationship(
        self, relationship: Relationship, change: RelationshipChange, *, restored_from: int | None
    ) -> Relationship:
        change = RelationshipChange.model_validate_json(change.model_dump_json())
        if relationship.version != change.expected_version + 1:
            raise RelationshipConflictError("The proposed version must follow the expected version")
        with self._connection.transaction():
            self._connection.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 3))", (relationship.key,)
            )
            with self._connection.cursor(row_factory=class_row(RelationshipEvent)) as cursor:
                request = cursor.execute(
                    _RELATIONSHIP_HISTORY + " WHERE change_id = %s", (change.id,)
                ).fetchone()
            if request is not None:
                caller = self._connection.execute(
                    "SELECT principal_id FROM esku.current_service()"
                ).fetchone()
                if caller and caller[0] != change.actor_id:
                    raise PermissionError("Only the original actor can retry this request")
                if (
                    request.version_id == relationship.id
                    and (request.before_version or 0) == change.expected_version
                    and request.restored_from_version == restored_from
                    and request.actor_id == change.actor_id
                    and request.reason == change.reason
                    and self.get_relationship(request.version_id) == relationship
                ):
                    return relationship
                raise RelationshipConflictError("Change ID already used for another request")
            (latest,) = self._connection.execute(
                "SELECT COALESCE(max(version), 0) FROM esku.relationship WHERE relationship_key = %s",
                (relationship.key,),
            ).fetchone()
            if latest != change.expected_version:
                raise RelationshipConflictError(f"Expected version {change.expected_version}, found {latest}")
            inserted = self._connection.execute(
                """
                INSERT INTO esku.relationship
                    (id, record, change_id, actor_id, change_reason, restored_from_version)
                VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING
                """,
                (relationship.id, Jsonb(relationship.model_dump(mode="json")), change.id,
                 change.actor_id, change.reason, restored_from),
            )
            if inserted.rowcount != 1:
                raise RelationshipConflictError("The version or change ID is already in use")
            self._insert_relationship_evidence(relationship)
            return relationship

    def register_inference(self, inference: Inference) -> None:
        inference = Inference.model_validate_json(inference.model_dump_json())
        inference_id = inference.id
        with self._connection.transaction(), self._connection.cursor() as cursor:
            if insert_record(self._connection, "inference", inference):
                cursor.executemany(
                    """
                    INSERT INTO esku.inference_premise (inference_id, atom_id, atom_version)
                    VALUES (%s, %s, %s)
                    """,
                    [(inference_id, premise.atom_id, premise.version) for premise in inference.premises],
                )
                cursor.executemany(
                    "INSERT INTO esku.inference_relationship (inference_id, relationship_id) VALUES (%s, %s)",
                    [(inference_id, relationship_id) for relationship_id in inference.relationship_ids],
                )

    def get_inference(self, inference_id: UUID) -> Inference | None:
        return read_record(self._connection, "inference", Inference, inference_id)

    def dependent_inference_ids(self, premise: AtomReference) -> tuple[UUID, ...]:
        rows = self._connection.execute(
            """
            SELECT inference_id FROM esku.inference_premise
            WHERE atom_id = %s AND atom_version = %s ORDER BY inference_id
            """,
            (premise.atom_id, premise.version),
        ).fetchall()
        return tuple(inference_id for (inference_id,) in rows)

    def inference_ids_using_relationship(self, relationship_version_id: UUID) -> tuple[UUID, ...]:
        rows = self._connection.execute(
            """
            SELECT inference_id FROM esku.inference_relationship
            WHERE relationship_id = %s ORDER BY inference_id
            """,
            (relationship_version_id,),
        ).fetchall()
        return tuple(inference_id for (inference_id,) in rows)

    def register_spatial_map(
        self, spatial_map: SpatialMap, positions: Sequence[SpatialRepresentation]
    ) -> None:
        spatial_map = SpatialMap.model_validate_json(spatial_map.model_dump_json())
        positions = tuple(sorted(
            (SpatialRepresentation.model_validate_json(position.model_dump_json()) for position in positions),
            key=lambda position: position.concept_id,
        ))
        if any(position.map_id != spatial_map.id for position in positions):
            raise SourceIntegrityError("Each position must refer to the registered map version")
        if len({position.concept_id for position in positions}) != len(positions):
            raise SourceIntegrityError("A concept can have one position per map version")

        with self._connection.transaction():
            if insert_record(self._connection, "spatial_map", spatial_map):
                for position in positions:
                    insert_record(self._connection, "spatial_representation", position)
            elif self.spatial_positions(spatial_map.id) != positions:
                raise SourceIntegrityError("Conflicting positions for an existing map version")

    def get_spatial_map(self, map_id: UUID) -> SpatialMap | None:
        return read_record(self._connection, "spatial_map", SpatialMap, map_id)

    def spatial_positions(self, map_id: UUID) -> tuple[SpatialRepresentation, ...]:
        rows = self._connection.execute(
            """
            SELECT id, record::text FROM esku.spatial_representation
            WHERE map_id = %s ORDER BY concept_id
            """,
            (map_id,),
        ).fetchall()
        positions = []
        for record_id, payload in rows:
            position = SpatialRepresentation.model_validate_json(payload)
            if position.id != record_id:
                raise SourceIntegrityError("Stored position identity does not match its key")
            positions.append(position)
        return tuple(positions)

    def save_atom(self, atom: KnowledgeAtom, change: AtomChange) -> AtomVersion:
        atom = KnowledgeAtom.model_validate_json(atom.model_dump_json())
        return self._write_atom(atom, change, restored_from_version=None)

    def restore_atom(self, atom_id: UUID, version: int, change: AtomChange) -> AtomVersion:
        if not 0 < version < change.expected_version:
            raise AtomConflictError("Select an earlier atom version to restore")
        previous = self.get_atom(atom_id, version)
        if previous is None:
            raise AtomConflictError("The version to restore does not exist")
        return self._write_atom(previous.atom, change, restored_from_version=version)

    def get_atom(self, atom_id: UUID, version: int | None = None) -> AtomVersion | None:
        row = self._connection.execute(
            """
            SELECT event.after_version, event.proposition_id,
                (event.snapshot || jsonb_build_object(
                    'key', atom.atom_key,
                    'origin', atom.origin,
                    'proposition', proposition.record,
                    'evidence', (
                        SELECT jsonb_agg(jsonb_build_object(
                            'statement_id', evidence.statement_id,
                            'role', evidence.role,
                            'note', evidence.note
                        ))
                        FROM esku.atom_evidence AS evidence
                        WHERE evidence.event_id = event.id
                    ),
                    'concept_ids', COALESCE((
                        SELECT jsonb_agg(link.concept_id)
                        FROM esku.atom_concept AS link
                        WHERE link.event_id = event.id
                    ), '[]'::jsonb)
                ))::text
            FROM esku.atom_event AS event
            JOIN esku.knowledge_atom AS atom ON atom.id = event.atom_id
            JOIN esku.proposition AS proposition ON proposition.id = event.proposition_id
            WHERE event.atom_id = %s AND (%s::bigint IS NULL OR event.after_version = %s)
            ORDER BY event.after_version DESC LIMIT 1
            """,
            (atom_id, version, version),
        ).fetchone()
        if row is None:
            return None
        stored_version, proposition_id, payload = row
        atom = KnowledgeAtom.model_validate_json(payload)
        if atom.id != atom_id or atom.proposition.id != proposition_id:
            raise SourceIntegrityError("Stored knowledge identity does not match its key")
        return AtomVersion(version=stored_version, atom=atom)

    def atom_history(self, atom_id: UUID) -> tuple[AtomEvent, ...]:
        with self._connection.cursor(row_factory=class_row(AtomEvent)) as cursor:
            cursor.execute(_EVENT_SELECT + " WHERE atom_id = %s ORDER BY after_version", (atom_id,))
            return tuple(cursor.fetchall())

    def _write_atom(
        self, atom: KnowledgeAtom, change: AtomChange, *, restored_from_version: int | None
    ) -> AtomVersion:
        atom_id = atom.id
        with self._connection.transaction():
            self._connection.execute(
                """
                INSERT INTO esku.knowledge_atom (id, atom_key, origin)
                VALUES (%s, %s, %s) ON CONFLICT DO NOTHING
                """,
                (atom_id, atom.key, atom.origin.value),
            )
            # Serialize edits without granting UPDATE on immutable atom identities.
            self._connection.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 1))", (str(atom_id),)
            )
            identity = self._connection.execute(
                "SELECT atom_key, origin FROM esku.knowledge_atom WHERE id = %s",
                (atom_id,),
            ).fetchone()
            if identity != (atom.key, atom.origin.value):
                raise AtomConflictError("The atom identity or origin conflicts with an existing record")

            with self._connection.cursor(row_factory=class_row(AtomEvent)) as cursor:
                previous = cursor.execute(_EVENT_SELECT + " WHERE id = %s", (change.id,)).fetchone()
            if previous is not None:
                return self._verify_retry(atom, change, restored_from_version, previous)

            (latest,) = self._connection.execute(
                "SELECT COALESCE(max(after_version), 0) FROM esku.atom_event WHERE atom_id = %s",
                (atom_id,),
            ).fetchone()
            if latest != change.expected_version:
                raise AtomConflictError(f"Expected atom version {change.expected_version}, found {latest}")

            version = latest + 1
            insert_record(self._connection, "proposition", atom.proposition)
            self._insert_version(atom, change, version, restored_from_version)
            return AtomVersion(version=version, atom=atom)

    def _verify_retry(
        self,
        atom: KnowledgeAtom,
        change: AtomChange,
        restored_from_version: int | None,
        previous: AtomEvent,
    ) -> AtomVersion:
        if (
            previous.atom_id == atom.id
            and (previous.before_version or 0) == change.expected_version
            and previous.restored_from_version == restored_from_version
            and previous.actor_id == change.actor_id
            and previous.reason == change.reason
        ):
            stored = self.get_atom(previous.atom_id, previous.after_version)
            if stored is not None and stored.atom.model_dump_json() == atom.model_dump_json():
                return stored
        raise AtomConflictError("The change ID already belongs to a different request")

    def _insert_version(
        self, atom: KnowledgeAtom, change: AtomChange, version: int, restored_from_version: int | None
    ) -> None:
        snapshot = atom.model_dump(
            mode="json", exclude={"key", "origin", "proposition", "evidence", "concept_ids"}
        )
        with self._connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO esku.atom_event (
                    id, atom_id, proposition_id, before_version, after_version,
                    restored_from_version, snapshot, actor_id, reason
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (id) DO NOTHING
                """,
                (
                    change.id, atom.id, atom.proposition.id, change.expected_version or None, version,
                    restored_from_version, Jsonb(snapshot), change.actor_id, change.reason,
                ),
            )
            if cursor.rowcount != 1:
                raise AtomConflictError("The change ID already belongs to a different request")
            cursor.executemany(
                "INSERT INTO esku.atom_evidence (event_id, statement_id, role, note) VALUES (%s, %s, %s, %s)",
                [
                    (change.id, evidence.statement_id, evidence.role.value, evidence.note)
                    for evidence in atom.evidence
                ],
            )
            cursor.executemany(
                "INSERT INTO esku.atom_concept (event_id, concept_id) VALUES (%s, %s)",
                [(change.id, concept_id) for concept_id in atom.concept_ids],
            )
            cursor.execute(
                """
                INSERT INTO esku.outbox_event (atom_event_id, event_type)
                VALUES (%s, 'knowledge_atom_changed')
                """,
                (change.id,),
            )
