"""Provision individual service logins and authenticate with PostgreSQL SCRAM."""

from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum
from typing import Iterator
from uuid import UUID

import psycopg
from psycopg import Connection, sql
from psycopg.conninfo import conninfo_to_dict
from pydantic import SecretStr

from core.knowledge_model.source import OriginalContent
from core.source_traceability.archive import OriginalStore, SourceAccessDenied


class Service(StrEnum):
    SOURCE = "source"
    KNOWLEDGE = "knowledge"
    READER = "reader"
    WORKER = "worker"
    BUDGET_ADMIN = "budget_admin"
    INDEXER = "indexer"
    GRAPH_READER = "graph_reader"
    CATALOGUE = "catalogue"
    CONTROLLER = "controller"


# Only fixed statements are used. Role names are always quoted as identifiers.
_GRANTS = {
    Service.SOURCE: (
        "EXECUTE ON FUNCTION esku.source_pdf(uuid)",
        "EXECUTE ON FUNCTION esku.pdf_readiness(uuid[])",
        "EXECUTE ON FUNCTION esku.save_pdf_reading(uuid, jsonb)",
        "INSERT ON esku.pdf_layout",
        "EXECUTE ON FUNCTION esku.source_markup(uuid)",
        "INSERT ON esku.markup_layout",
        "SELECT, INSERT ON esku.source_document, esku.source_revision, esku.plain_text_fragment, "
        "esku.source_section, esku.source_statement",
        "INSERT (revision_id, event_type) ON esku.outbox_event",
    ),
    Service.KNOWLEDGE: (
        "SELECT, INSERT ON esku.concept, esku.proposition, esku.knowledge_atom, esku.atom_event, "
        "esku.atom_evidence, esku.atom_concept, esku.relationship, esku.relationship_evidence, "
        "esku.inference, esku.inference_premise, esku.inference_relationship, "
        "esku.spatial_map, esku.spatial_representation, esku.model_execution",
        "INSERT (atom_event_id, event_type) ON esku.outbox_event",
    ),
    Service.READER: (
        "EXECUTE ON FUNCTION esku.reader_pdf(uuid)",
        "EXECUTE ON FUNCTION esku.reader_markup(uuid)",
        "EXECUTE ON FUNCTION esku.reader_pdf_order(uuid, text)",
        "EXECUTE ON FUNCTION esku.reader_pdf_history(uuid)",
        "SELECT, INSERT (owner_id, revision_id, ticket, evidence, candidates) ON esku.review_checkpoint",
        "SELECT, INSERT (owner_id, revision_id, concept_id, paragraph, block_id, page, unit, fingerprint) "
        "ON esku.concept_pointer",
        "EXECUTE ON FUNCTION esku.reader_original(uuid)",
        "SELECT, INSERT (id, record), UPDATE (temporal_run_id) ON esku.verification_job",
    ),
    Service.WORKER: (
        "EXECUTE ON FUNCTION esku.job_original(uuid)",
        "SELECT, UPDATE (status, result, failure_code, finished_at) ON esku.verification_job",
    ),
    Service.BUDGET_ADMIN: ("SELECT, INSERT (id, record) ON esku.external_budget",),
    Service.CATALOGUE: (
        "SELECT, INSERT ON esku.public_citation, esku.series_register",
        "SELECT, INSERT ON esku.discovery_set, esku.discovery_record, esku.discovery_observation",
    ),
    Service.CONTROLLER: (
        "SELECT, INSERT (owner_id, job_id, revision_id, reader_id, specification) ON esku.embedding_plan",
        "SELECT, INSERT (owner_id, job_id, ordinal, ticket, token_count, reserve_micros, terms) "
        "ON esku.embedding_attempt",
        "SELECT, INSERT (owner_id, job_id, ordinal, object_key, sha256, version_id, entries, run) "
        "ON esku.embedding_receipt",
    ),
    Service.GRAPH_READER: ("SELECT ON esku.projection_event",),
    Service.INDEXER: (
        "EXECUTE ON FUNCTION esku.assigned_projection(uuid)",
        "SELECT ON esku.projection_event",
        "SELECT, INSERT (generation, event_id) ON esku.projection_receipt",
    ),
}


def provision_service(
    admin: Connection, service: Service, principal_id: UUID, password: SecretStr
) -> str:
    """Create a fresh login on a dedicated cluster. Never adopt an existing role."""
    login = f"esku_{service.value}_{principal_id.hex}"
    raw = password.get_secret_value().encode()
    if len(raw) < 32 or b"\x00" in raw:
        raise ValueError("Supply a generated service secret of at least 32 bytes")
    role = sql.Identifier(login)
    with admin.transaction():
        verifier = admin.pgconn.encrypt_password(raw, login.encode(), b"scram-sha-256")
        admin.execute(
            sql.SQL("CREATE ROLE {} LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE "
                    "NOREPLICATION NOBYPASSRLS PASSWORD {}").format(role, sql.Literal(verifier.decode()))
        )
        admin.execute(
            "INSERT INTO esku.service_identity (login_name, principal_id, service) VALUES (%s, %s, %s)",
            (login, principal_id, service.value),
        )
        for grant in (
            "USAGE ON SCHEMA esku", "EXECUTE ON FUNCTION esku.current_service()", *_GRANTS[service],
        ):
            admin.execute(sql.SQL("GRANT " + grant + " TO {}").format(role))
    return login


@dataclass(frozen=True)
class ServiceDatabase:
    """Use a private DSN. Cleartext transport is allowed only on explicit IPv4 loopback."""

    dsn: SecretStr

    @contextmanager
    def connect(self, expected: Service) -> Iterator[Connection]:
        dsn = self.dsn.get_secret_value()
        try:
            settings = conninfo_to_dict(dsn)
        except psycopg.ProgrammingError:
            raise ValueError("Invalid service database configuration") from None
        if not all(settings.get(key) for key in ("user", "host", "dbname")) or "service" in settings:
            raise ValueError("Set an explicit service user, database and host")
        if settings["host"].startswith(("/", "@")) or "," in settings["host"]:
            raise ValueError("Specify one TCP service host")
        kwargs = {"require_auth": "scram-sha-256", "sslmode": "verify-full", "gssencmode": "disable"}
        if settings.get("sslmode") == "disable":
            if settings["host"] != "127.0.0.1" or settings.get("hostaddr", "127.0.0.1") != "127.0.0.1":
                raise ValueError("Cleartext service transport is limited to local tests")
            kwargs.update(sslmode="disable", hostaddr="127.0.0.1")
        with psycopg.connect(dsn, autocommit=True, **kwargs) as connection:
            row = connection.execute("SELECT service FROM esku.current_service()").fetchone()
            if row != (expected.value,):
                raise SourceAccessDenied("Service identity mismatch")
            yield connection


def read_original(database: ServiceDatabase, originals: OriginalStore, revision_id: UUID) -> bytes:
    """Resolve the principal from the authenticated connection, never the request."""
    with database.connect(Service.READER) as connection:
        (value,) = connection.execute(
            "SELECT esku.reader_original(%s)::text", (revision_id,)
        ).fetchone()
    if value is None:
        raise SourceAccessDenied("Original source access denied")
    fingerprint = OriginalContent.model_validate_json(value)
    payload = originals.get(fingerprint)
    fingerprint.verify(payload)
    return payload
