import os
from contextlib import contextmanager
from io import BytesIO
from ssl import create_default_context

import psycopg
from qdrant_client import QdrantClient

from evaluation import semantic_reference as ref
from infrastructure.object_storage.s3 import S3OriginalStore
from infrastructure.pdf_import import approve_pdf, import_pdf
from infrastructure.postgresql.services import Service
from infrastructure.postgresql.source_repository import SourceRepository
from infrastructure.publications import register


@contextmanager
def training(source_database, service_factory, s3, create_bucket):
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
