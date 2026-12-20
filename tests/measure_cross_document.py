"""Opt-in PDF transfer measurement with one reader and a network-disabled model worker."""

import json
import os
from contextlib import ExitStack, contextmanager
from dataclasses import asdict
from pathlib import Path

from core.knowledge_model.entailment import fingerprint
from core.knowledge_model.source import SourceIntegrityError
from evaluation.cross_document import grade
from evaluation.cross_document_source import BODIES, TITLES, publication
from infrastructure.paragraph_view import materialize
from infrastructure.postgresql.services import Service
from measure_paragraphs import infer
from semantic_fixture import training


@contextmanager
def corpus(source_database, service_factory, s3, create_bucket):
    identities = {s: service_factory(s) for s in (Service.SOURCE, Service.READER)}
    args = []
    with ExitStack() as stack:
        for code in TITLES:
            ref = publication(code)
            db, reader, store, rev, _ = stack.enter_context(
                training(source_database, identities.__getitem__, s3, create_bucket, ref=ref))
            args.append((reader, store, rev, {k: fingerprint(v) for k, v in ref.TEXTS.items()}))
        yield args, db, identities[Service.READER][0]


def observe(sources, worker):
    before = [materialize(*s) for s in sources]
    texts = [t for view in before for t in view.paragraphs]
    if texts != list(BODIES.values()) or len({v.original for v in before}) != 3:
        raise SourceIntegrityError("Changed document order or source bodies")
    result = worker(texts, transfer=True)
    if before != [materialize(*s) for s in sources]:
        raise SourceIntegrityError("Changed document evidence")
    return [asdict(v) for v in before], result


def test_measure(source_database, service_factory, s3, create_bucket):
    with corpus(source_database, service_factory, s3, create_bucket) as (sources, _, _):
        views, result = observe(sources, infer)
        with Path(os.environ["ESKU_RESULT"]).open("x") as out:
            json.dump(dict(sources=views, result=result, report=grade(result)), out, default=str, separators=(",", ":"), allow_nan=False)
