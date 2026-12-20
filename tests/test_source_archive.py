from unittest.mock import Mock
from uuid import uuid4

import pytest

from core.knowledge_model.source import Permission, SourceRights
from core.source_traceability.archive import (
    OriginalStore,
    SourceAccessDenied,
    SourceArchive,
    SourceCatalog,
)


@pytest.mark.parametrize("collection", [Permission.UNKNOWN, Permission.PROHIBITED])
def test_collection_rights_are_checked_before_any_write(document, source, original, collection):
    revision = source.revision.model_copy(update={"rights": SourceRights(collection=collection)})
    catalog = Mock(spec=SourceCatalog)
    objects = Mock(spec=OriginalStore)

    with pytest.raises(SourceAccessDenied, match="Collection permission"):
        SourceArchive(catalog, objects).register_text_source(document, revision, original)

    objects.put.assert_not_called()
    catalog.register_text_source.assert_not_called()


def test_denied_read_does_not_contact_object_storage(source):
    catalog = Mock(spec=SourceCatalog)
    catalog.authorized_original.return_value = None
    objects = Mock(spec=OriginalStore)
    principal_id = uuid4()

    with pytest.raises(SourceAccessDenied, match="Original source access denied"):
        SourceArchive(catalog, objects).read_original(
            revision_id=source.revision.id, principal_id=principal_id
        )

    catalog.authorized_original.assert_called_once_with(source.revision.id, principal_id)
    objects.get.assert_not_called()
