"""Bind independent subject selections to current numbered evidence without a model call."""

import re
from collections import defaultdict
from typing import Literal
from uuid import UUID

from pydantic import Field

from core.knowledge_model.entailment import Digest, fingerprint
from core.knowledge_model.knowledge import Concept
from core.knowledge_model.pdf import Box
from core.knowledge_model.records import Record
from core.knowledge_model.source import OriginalContent, Permission, SourceIntegrityError
from core.knowledge_model.structure import PROFILE
from core.source_traceability.archive import SourceAccessDenied
from infrastructure.iaea_page_review import page_screen
from infrastructure.pdf_import import read_order
from infrastructure.pdf_revisions import revision_history
from infrastructure.postgresql.services import Service

POLICY = "concept-pointer/1"
_UNIT = re.compile(r"^\s*(Principle|Requirement)\s+([1-9][0-9]{0,3})\s*[:.–-]", re.I)


class Selection(Record):
    concept: UUID
    paragraph: str = Field(max_length=32, pattern=r"^[0-9]+([.][0-9]+){1,6}$")
    page: int = Field(gt=0)
    unit: str = Field(pattern=r"^(Principle|Requirement) [1-9][0-9]{0,3}$")


class Location(Record):
    statement: UUID
    page: int
    line: int
    box: Box
    start: int
    end: int


class Pointer(Record):
    """A proposed subject association. The source coordinates are not a truth label."""

    selection: Selection
    revision: UUID
    block: UUID
    locations: tuple[Location, ...] = Field(min_length=1)
    fingerprint: Digest
    status: Literal["proposed"] = "proposed"


def locate(source, order, original: OriginalContent, concepts: tuple[Concept, ...],
           choices: tuple[Selection, ...]) -> tuple[Pointer, ...]:
    """Check the indicated paragraph, edition and preceding unit without searching for label text."""
    revision = source.revision
    if revision.language != "en" or revision.rights.collection != Permission.ALLOWED:
        raise SourceAccessDenied("An English edition with local reading access is required")
    if revision.original != original or revision.id != order.revision_id or order.profile != PROFILE:
        raise SourceIntegrityError("Wrong edition or reading profile")
    topics = {topic.id: topic for topic in concepts}
    if (len(topics) != len(concepts) or not 1 <= len(choices) <= 500
            or len({(s.concept, s.paragraph) for s in choices}) != len(choices)
            or any(s.concept not in topics for s in choices)):
        raise ValueError("Expected distinct, registered concept selections")

    anchors = {a.statement.id: a for a in source.anchors()}
    current = None
    candidates = defaultdict(list)
    wanted = {s.paragraph for s in choices}
    for block in order.blocks:
        first = anchors[block.statements[0]]
        marker = _UNIT.match(first.fragment.text)
        if marker:
            current = (f"{marker[1].title()} {marker[2]}", first)
        if block.number in wanted:
            candidates[block.number].append((block, current))

    results = []
    for selection in choices:
        options = candidates[selection.paragraph]
        if len(options) != 1:
            raise SourceIntegrityError("Missing or ambiguous paragraph")
        block, marker = options[0]
        if block.kind != "paragraph" or block.issue or not marker or marker[0] != selection.unit:
            raise SourceIntegrityError("Unreviewable paragraph or incorrect unit")
        lines = tuple(anchors[s] for s in block.statements)
        if lines[0].page != selection.page or lines[0].paragraph != selection.paragraph:
            raise SourceIntegrityError("Incorrect physical page or paragraph")
        pages = tuple(dict.fromkeys(a.page for a in (marker[1], *lines)))
        if page_screen(original, pages) != "no_flag":
            raise SourceIntegrityError("Held or unreviewed evidence")
        locations = tuple(Location(statement=a.statement.id, page=a.page, line=a.line, box=a.box,
                                   start=a.fragment.start, end=a.fragment.end) for a in lines)
        stamp = fingerprint([POLICY, PROFILE, revision.model_dump(mode="json"), str(marker[1].statement.id),
                             topics[selection.concept].model_dump(mode="json"), selection.model_dump(mode="json"),
                             str(block.id), [p.model_dump(mode="json") for p in locations]])
        results.append(Pointer(selection=selection, revision=revision.id, block=block.id,
                               locations=locations, fingerprint=stamp))
    return tuple(results)


def _active(reader, revision_id):
    if revision_history(reader, revision_id).state == "superseded":
        raise SourceAccessDenied("Historical edition requires separate review")


def pointers(reader, originals, revision_id: UUID, original: OriginalContent,
             concepts: tuple[Concept, ...], choices: tuple[Selection, ...], *,
             register: bool = False) -> tuple[Pointer, ...]:
    """Resolve and compare private references. Repeating a complete batch is idempotent."""
    _active(reader, revision_id)
    source, order = read_order(reader, originals, revision_id, profile=PROFILE)
    bound = locate(source, order, original, concepts, choices)
    with reader.connect(Service.READER) as db, db.transaction():
        for item in bound:
            s = item.selection
            key = (revision_id, s.concept, s.paragraph)
            target = (item.block, s.page, s.unit, item.fingerprint)
            if register:
                db.execute(
                    """INSERT INTO esku.concept_pointer
                       (owner_id, revision_id, concept_id, paragraph, block_id, page, unit, fingerprint)
                       SELECT principal_id, %s, %s, %s, %s, %s, %s, %s FROM esku.current_service()
                       ON CONFLICT DO NOTHING""", key + target)
            row = db.execute(
                """SELECT block_id, page, unit, fingerprint FROM esku.concept_pointer
                   WHERE revision_id=%s AND concept_id=%s AND paragraph=%s""", key,
            ).fetchone()
            if row != target:
                raise SourceIntegrityError("Missing or changed concept pointer")
    _active(reader, revision_id)
    return bound


def for_concept(reader, originals, revision_id: UUID, original: OriginalContent,
                topic: Concept) -> tuple[Pointer, ...]:
    """Reopen a selected concept in one edition. Never treat a ranking as an answer."""
    _active(reader, revision_id)
    with reader.connect(Service.READER) as db:
        rows = db.execute(
            """SELECT paragraph, page, unit FROM esku.concept_pointer
               WHERE revision_id=%s AND concept_id=%s ORDER BY page, paragraph LIMIT 501""",
            (revision_id, topic.id),
        ).fetchall()
    if not rows:
        return ()
    choices = tuple(Selection(concept=topic.id, paragraph=p, page=n, unit=u) for p, n, u in rows)
    return pointers(reader, originals, revision_id, original, (topic,), choices)
