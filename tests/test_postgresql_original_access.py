from uuid import uuid4

import psycopg
import pytest
from psycopg import errors, sql

from core.knowledge_model.source import PlainTextSource, SourceRights
from infrastructure.postgresql.source_repository import SourceRepository


def test_original_access_migration_preserves_existing_records(
    create_database, source_migrations, document, source
):
    with psycopg.connect(create_database(), autocommit=True) as connection:
        connection.execute(source_migrations[0])
        repository = SourceRepository(connection)
        repository.register_text_source(document, source)
        for migration in source_migrations[1:]:
            connection.execute(migration)

        revision = source.revision
        principal_id = uuid4()
        assert repository.get_revision(revision.id) == revision
        assert repository.authorized_original(revision.id, principal_id) is None
        repository.grant_original_read(revision_id=revision.id, principal_id=principal_id)
        assert repository.authorized_original(revision.id, principal_id) == revision.original


def test_least_privilege_reader_checks_grants_and_rights(source_database, document, source, original):
    reader = sql.Identifier(f"esku_reader_{uuid4().hex}")
    revision = source.revision
    second_edition = revision.model_copy(update={"edition_key": "second"})
    unknown_rights = revision.model_copy(update={"rights": SourceRights(), "edition_key": "draft"})
    principal_id = uuid4()
    other_principal = uuid4()

    with psycopg.connect(source_database, autocommit=True) as admin:
        repository = SourceRepository(admin)
        repository.register_text_source(document, source)
        repository.register_text_source(document, PlainTextSource(second_edition, original))
        repository.register_text_source(document, PlainTextSource(unknown_rights, original))
        repository.grant_original_read(revision_id=unknown_rights.id, principal_id=principal_id)
        admin.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(reader))
        try:
            admin.execute(sql.SQL("GRANT USAGE ON SCHEMA esku TO {}").format(reader))
            with psycopg.connect(source_database, autocommit=True) as reader_connection:
                reader_connection.execute(sql.SQL("SET ROLE {}").format(reader))
                access = SourceRepository(reader_connection)
                with pytest.raises(errors.InsufficientPrivilege):
                    access.authorized_original(revision.id, principal_id)
                admin.execute(
                    sql.SQL("GRANT EXECUTE ON FUNCTION esku.authorized_original(uuid, uuid) TO {}")
                    .format(reader)
                )
                assert access.authorized_original(revision.id, principal_id) is None
                repository.grant_original_read(revision_id=revision.id, principal_id=principal_id)
                assert access.authorized_original(revision.id, principal_id) == revision.original
                assert access.authorized_original(revision.id, other_principal) is None
                assert access.authorized_original(second_edition.id, principal_id) is None
                assert access.authorized_original(unknown_rights.id, principal_id) is None
                with pytest.raises(errors.InsufficientPrivilege):
                    access.get_revision(revision.id)
                with pytest.raises(errors.InsufficientPrivilege):
                    access.grant_original_read(revision_id=revision.id, principal_id=other_principal)
                repository.revoke_original_read(revision_id=revision.id, principal_id=principal_id)
                assert access.authorized_original(revision.id, principal_id) is None
        finally:
            admin.execute(sql.SQL("DROP OWNED BY {}").format(reader))
            admin.execute(sql.SQL("DROP ROLE {}").format(reader))
