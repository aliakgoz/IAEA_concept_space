"""Read one relationship change through an authenticated internal knowledge connection."""

import argparse
import json
import os
from uuid import UUID

from pydantic import SecretStr

from core.knowledge_model.relations import AtomReference, Relationship
from infrastructure.postgresql.knowledge_repository import KnowledgeRepository
from infrastructure.postgresql.services import Service, ServiceDatabase


def _snapshot(repository: KnowledgeRepository, item: Relationship) -> dict:
    fields = item.model_dump(mode="json", exclude={"key", "version"})
    for name in ("source", "target"):
        endpoint = getattr(item, name)
        if isinstance(endpoint, AtomReference):
            record = repository.get_atom(endpoint.atom_id, endpoint.version)
            if record is None:
                raise LookupError("An exact atom endpoint is unavailable")
            atom = record.atom
            fields[name]["provenance"] = {
                "origin": atom.origin.value,
                "validation": atom.validation.status.value,
                "confidence": atom.confidence,
                "scope": atom.proposition.scope,
                "applicability": atom.applicability,
                "regulatory_status": atom.regulatory_status,
            }
    return {"version_id": str(item.id), "version": item.version, "fields": fields}


def review(database: ServiceDatabase, version_id: UUID) -> dict:
    """Compare the requested version to its actual stored predecessor."""
    with database.connect(Service.KNOWLEDGE) as connection, connection.transaction():
        connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        repository = KnowledgeRepository(connection)
        event = repository.relationship_event(version_id)
        item = repository.get_relationship(version_id)
        if event is None or item is None:
            raise LookupError("Relationship version not found")
        before = None
        if event.before_version is not None:
            previous = repository.relationship_version(item.key, event.before_version)
            if previous is None:
                raise LookupError("Relationship predecessor not found")
            before = _snapshot(repository, previous)
        after = _snapshot(repository, item)
        changed = None if before is None else sorted(
            name for name, value in after["fields"].items() if value != before["fields"][name]
        )
        return {
            "relationship_id": str(item.relationship_id),
            "event": event.model_dump(mode="json"),
            "legacy": event.legacy,
            "before": before,
            "after": after,
            "changed_fields": changed,
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect one immutable relationship change")
    parser.add_argument("version_id", type=UUID)
    args = parser.parse_args()
    dsn = os.environ.get("ESKU_KNOWLEDGE_DSN")
    if not dsn:
        parser.error("Set ESKU_KNOWLEDGE_DSN in private configuration")
    try:
        report = review(ServiceDatabase(SecretStr(dsn)), args.version_id)
    except LookupError as error:
        parser.error(str(error))
    print(json.dumps(report, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
