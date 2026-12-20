import os
from contextlib import contextmanager
from io import BytesIO
from ssl import create_default_context

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from pydantic import SecretStr
from qdrant_client import QdrantClient

from evaluation import semantic_reference as ref
from infrastructure.object_storage.s3 import S3OriginalStore
from infrastructure.pdf_import import approve_pdf, import_pdf
from infrastructure.postgresql.services import Service, ServiceDatabase
from infrastructure.postgresql.source_repository import SourceRepository
from infrastructure.publications import register


@contextmanager
def training(source_database, service_factory, s3, create_bucket, *, ref=ref):
    owner, writer = service_factory(Service.SOURCE)
    principal, reader = service_factory(Service.READER)
    store = S3OriginalStore(s3, create_bucket(versioned=True))
    with psycopg.connect(source_database, autocommit=True) as db:
        register(db, (ref.CITATION,))
        revision = approve_pdf(db, citation_id=ref.CITATION.id, principal_id=owner,
                               document=ref.DOCUMENT, edition_key=ref.VERSION, original=ref.ORIGINAL,
                               rights=ref.RIGHTS, language="en", applicability="Local evaluation")
        import_pdf(writer, store, revision.id, lambda: BytesIO(ref.PDF))
        SourceRepository(db).grant_original_read(revision_id=revision.id, principal_id=principal)
        yield db, reader, store, revision.id, store._bucket


def vectors():
    return QdrantClient(
        host="127.0.0.1", port=int(os.environ["ESKU_TEST_QDRANT_PORT"]), https=True,
        api_key=os.environ["ESKU_TEST_QDRANT_API_KEY"],
        verify=create_default_context(cafile=os.environ["ESKU_TEST_QDRANT_CA"]),
        trust_env=False, check_compatibility=False,
    )


def rebind(service, database):
    return ServiceDatabase(SecretStr(make_conninfo(
        service.dsn.get_secret_value(), dbname=conninfo_to_dict(database)["dbname"])))


def restore_training(db, source_database, restore_database, request):
    """Restore this disposable training database and clean up its copied role grants."""
    roles = db.execute("SELECT login_name FROM esku.service_identity").fetchall()
    database = restore_database(source_database)

    def release_copy_grants():
        with psycopg.connect(database, autocommit=True) as copy:
            for role, in roles:
                copy.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(role)))

    request.addfinalizer(release_copy_grants)
    return database
