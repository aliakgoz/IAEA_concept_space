"""Bounded local candidate retrieval for a single approved development revision."""

import re
import time
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
from uuid import UUID, uuid4

from qdrant_client import models as qm

from core.knowledge_model.pdf import PdfAnchor
from core.knowledge_model.source import Permission, SourceRevision, require_english
from core.knowledge_model.structure import PROFILE
from core.source_traceability.archive import SourceAccessDenied
from infrastructure.pdf_import import _checked_order
from infrastructure.pdf_revisions import _history
from infrastructure.postgresql.services import Service


@dataclass(frozen=True)
class Evidence:
    block: UUID
    number: str
    text: str
    anchors: tuple[PdfAnchor, ...]


def _approved(row, revision_id):
    if not row:
        raise SourceAccessDenied("No reader grant")
    revision = SourceRevision.model_validate_json(row[0])
    require_english(revision.language)
    if (revision.id != revision_id or revision.rights.collection != Permission.ALLOWED
            or revision.rights.ai_processing != Permission.ALLOWED
            or _history(row[3:]).state == "superseded"):
        raise SourceAccessDenied("Current revision and explicit model permission required")


def recheck(reader, revision_id):
    with reader.connect(Service.READER) as db:
        row = db.execute(
            """SELECT p.revision::text, NULL, NULL, h.*
               FROM esku.reader_pdf_order(%s, %s) p CROSS JOIN esku.reader_pdf_history(%s) h""",
            (revision_id, PROFILE, revision_id),
        ).fetchone()
    _approved(row, revision_id)


def approved_source(reader, originals, revision_id):
    with reader.connect(Service.READER) as db:
        row = db.execute(
            """SELECT p.revision::text, p.layout::text, p.reading::text, h.*
               FROM esku.reader_pdf_order(%s, %s) p CROSS JOIN esku.reader_pdf_history(%s) h""",
            (revision_id, PROFILE, revision_id),
        ).fetchone()
    _approved(row, revision_id)
    return _checked_order(row, originals, revision_id, PROFILE)


def approved_passages(reader, originals, revision_id):
    return numbered_passages(*approved_source(reader, originals, revision_id))


def numbered_passages(source, order):
    anchors = {a.statement.id: a for a in source.anchors()}
    passages = {}
    for block in order.blocks:
        if block.kind != "paragraph" or not block.number:
            continue
        if block.number in passages:
            raise ValueError("Ambiguous numbered paragraph")
        lines = tuple(anchors[s] for s in block.statements)
        text = " ".join(source.resolve(line.fragment) for line in lines)
        passages[block.number] = Evidence(block.id, block.number, text, lines)
    if not passages:
        raise ValueError("No numbered evidence")
    return passages


def graph_candidates(passages, seeds):
    """Resolve one explicit, directed reference within the authorized paragraph set."""
    result = []
    for key in seeds:
        for target in re.findall(r"\bparagraph ([0-9]+(?:\.[0-9]+)+)\b(?!\.[0-9])",
                                 passages[key].text, flags=re.IGNORECASE):
            if target in passages and target != key and target not in result:
                result.append(target)
    return result


def fuse(groups, k, limit):
    weights = defaultdict(float)
    for group in groups:
        for rank, key in enumerate(dict.fromkeys(group), 1):
            weights[key] += 1 / (k + rank)
    return sorted(weights, key=lambda key: (-weights[key], key))[:limit]


def _values(vector, version):
    if vector.version != version:
        raise ValueError("Mixed embedding versions")
    return {
        "dense": vector.dense.tolist(),
        "terms": qm.SparseVector(indices=list(vector.sparse), values=list(vector.sparse.values())),
        "tokens": vector.tokens.tolist(),
    }


@contextmanager
def candidate_index(client, entries, version):
    """Use an isolated, disposable TLS test server. Never store text or canonical records."""
    name = "dev_" + version[:12] + "_" + uuid4().hex
    keys = list(entries)
    if not keys:
        raise ValueError("Empty candidate index")
    points = [qm.PointStruct(id=i, vector=_values(entries[key], version)) for i, key in enumerate(keys)]
    client.create_collection(
        collection_name=name,
        vectors_config={
            "dense": qm.VectorParams(size=1024, distance=qm.Distance.COSINE),
            "tokens": qm.VectorParams(size=1024, distance=qm.Distance.COSINE,
                                      hnsw_config=qm.HnswConfigDiff(m=0),
                                      multivector_config=qm.MultiVectorConfig(
                                          comparator=qm.MultiVectorComparator.MAX_SIM)),
        },
        sparse_vectors_config={"terms": qm.SparseVectorParams()},
        hnsw_config=qm.HnswConfigDiff(m=16, ef_construct=100, full_scan_threshold=10),
        optimizers_config=qm.OptimizersConfigDiff(indexing_threshold=10, default_segment_number=1),
    )
    try:
        client.upsert(collection_name=name, points=points, wait=True)
        until = time.monotonic() + 35
        while True:
            info = client.get_collection(name)
            if (info.status == qm.CollectionStatus.GREEN and info.points_count == len(keys)
                    and (info.indexed_vectors_count or 0) >= len(keys)):
                break
            if time.monotonic() > until:
                raise RuntimeError("HNSW index was not ready")
            time.sleep(0.25)

        def rankings(query, *, limit, ef):
            values = _values(query, version)

            def run(channel, exact=False):
                result = client.query_points(
                    collection_name=name, query=values[channel], using=channel, limit=limit,
                    search_params=qm.SearchParams(hnsw_ef=ef, exact=exact),
                    with_payload=False, with_vectors=False,
                )
                return [keys[hit.id] for hit in result.points]

            return dict(dense=run("dense"), exact_dense=run("dense", True),
                        sparse=run("terms"), multi=run("tokens", True))

        yield rankings, info.indexed_vectors_count
    finally:
        client.delete_collection(name)
