"""Read and insert immutable canonical PostgreSQL records."""

from typing import TypeVar
from uuid import UUID

from psycopg import Connection, sql
from psycopg.types.json import Jsonb

from core.knowledge_model.records import IdentifiedRecord
from core.knowledge_model.source import SourceIntegrityError

_Record = TypeVar("_Record", bound=IdentifiedRecord)


def read_record(
    connection: Connection, table: str, model: type[_Record], record_id: UUID
) -> _Record | None:
    query = sql.SQL("SELECT record::text FROM esku.{} WHERE id = %s").format(sql.Identifier(table))
    row = connection.execute(query, (record_id,)).fetchone()
    if row is None:
        return None
    record = model.model_validate_json(row[0])
    if record.id != record_id:
        raise SourceIntegrityError("Stored record identity does not match its key")
    return record


def insert_record(connection: Connection, table: str, record: _Record) -> bool:
    query = sql.SQL(
        "INSERT INTO esku.{} (id, record) VALUES (%s, %s) ON CONFLICT DO NOTHING"
    ).format(sql.Identifier(table))
    cursor = connection.execute(query, (record.id, Jsonb(record.model_dump(mode="json"))))
    if cursor.rowcount == 1:
        return True
    if read_record(connection, table, type(record), record.id) != record:
        raise SourceIntegrityError(f"Conflicting canonical record for {record.id}")
    return False
