"""The application requires reviewed English sources and an English query contract."""

import json
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError

from core.knowledge_model.source import SourceIntegrityError, require_english
from core.source_traceability.text_input import import_plain_text
from evaluation import inference_reference, semantic_reference
from evaluation.element_reference import TEXT
from infrastructure.hybrid_search import _approved
from infrastructure.markup_import import approve_markup
from infrastructure.pdf_import import _checked_source, approve_pdf
from infrastructure.pdf_search import search_pdf
from infrastructure.semantic_review import Request


@pytest.mark.parametrize("language", ["en", "EN", "en-US", "en-GB", "en-001"])
def test_english_metadata(language):
    require_english(language)


@pytest.mark.parametrize("language", [None, "", "und", "es", "en_US", "en-", "en-extra", "en-US\n", "fr-en"])
def test_unsupported_or_unknown_language_is_not_inferred(language):
    with pytest.raises(SourceIntegrityError, match="English edition"):
        require_english(language)


@pytest.mark.parametrize("language", [None, "de"])
def test_language_checked_before_io_and_after_restore(document, make_source, language):
    source = make_source(b"Example only.")
    edition = source.revision.model_copy(update={"language": language})
    # No connection, stream or object store is available. These checks must run first.
    with pytest.raises(SourceIntegrityError, match="English edition"):
        import_plain_text(None, document, edition, None)
    with pytest.raises(SourceIntegrityError, match="English edition"):
        approve_pdf(None, citation_id=uuid4(), principal_id=uuid4(), document=document,
                    edition_key="fixture", original=edition.original, rights=edition.rights,
                    language=language)
    with pytest.raises(SourceIntegrityError, match="English edition"):
        approve_markup(None, document=document, revision=edition.model_copy(
            update={"media_type": "text/html"}), principal_id=uuid4())
    row = (edition.model_dump_json(), None, None, None, None, None, None)
    with pytest.raises(SourceIntegrityError, match="English edition"):
        _checked_source(row, None, edition.id)
    with pytest.raises(SourceIntegrityError, match="English edition"):
        _approved(row, edition.id)


def test_queries_use_english_contract():
    args = dict(revision=uuid4(), query="Inspection records", candidates=("1.1",))
    assert Request(**args).language == "en"
    with pytest.raises(ValidationError):
        Request(language="fr", **args)
    with pytest.raises(SourceIntegrityError, match="English edition"):
        search_pdf(None, None, args["revision"], args["query"], language="fr")


def test_english_benchmarks_have_distinct_versions_and_no_translation_channel():
    assert semantic_reference.QUERY_VERSION == "english-search/2"
    assert inference_reference.VERSION == "english-context-probes/2"
    assert inference_reference.CASES[7].topic == "passive voice"
    assert TEXT[2] == "Linked  record & evidence — approved."
    cases = semantic_reference.QUERIES
    assert len(cases) == 24 and len(inference_reference.CASES) == 40
    assert all(group in {"literal", "paraphrase", "question", "scope", "quantity",
                         "exception", "negative"} for group, _, _ in cases)
    path = Path(semantic_reference.__file__).parent
    assert json.loads((path / "hybrid_en_v2.json").read_text())["digest"] == semantic_reference.DIGEST
