"""Local, read-only paragraph navigation by exact labels and paired context clues."""

import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
from uuid import UUID

from core.knowledge_model.entailment import fingerprint
from core.knowledge_model.knowledge import Concept
from core.knowledge_model.source import OriginalContent, Permission, SourceIntegrityError
from core.knowledge_model.structure import PROFILE
from core.source_traceability.archive import SourceAccessDenied
from infrastructure.concept_pointers import Selection, _active, _UNIT, locate
from infrastructure.iaea_page_review import page_screen
from infrastructure.pdf_import import read_order

VERSION = "context-lookup/2"
GAP = 24
_BREAK = re.compile(r"(?<!\d)[.!?]|[!?;]|\.(?=\s|$)")
_WORD = re.compile(r"[a-z0-9]+")
_CAVEAT = re.compile(r"\b(?:not|never|without|except|unless|only|subject to|provided that|however|no)\b")


@dataclass(frozen=True)
class Match:
    """Unverified search result. No source text or answer is retained."""

    selection: Selection
    block: UUID
    marker: UUID
    label: bool
    cues: tuple[str, ...]
    check_scope: bool
    stamp: str


@dataclass(frozen=True)
class Scan:
    edition: UUID
    policy: str
    eligible: tuple[UUID, ...]
    excluded: dict[str, int]
    hits: tuple[Match, ...]


@lru_cache(maxsize=256)
def _pattern(group):
    # Only curated alternatives and final prefix stars. No user-supplied regex.
    if not isinstance(group, str) or not 1 <= len(group) <= 320:
        raise ValueError("Invalid query length")
    options = group.split("|")
    if not all(re.fullmatch(r"[a-z]{2,40}\*?(?: [a-z]{1,40}\*?){0,5}", part) for part in options):
        raise ValueError("Invalid term group")
    expr = "|".join(o.replace("*", "[a-z]*") for o in options)
    return re.compile(r"\b(?:" + expr + r")\b")


def _clean(text):
    return " ".join(_WORD.findall(text.casefold()))


def _paired(sentence, one, two):
    """The two term spans must be distinct and close, in either order."""
    left = list(one.finditer(sentence))
    if not left:
        return False
    right = list(two.finditer(sentence))
    if not right:
        return False
    # Sweep both ordered lists. The nearest completed match suffices.
    for before, after in ((left, right), (right, left)):
        i = 0
        for b in after:
            while i < len(before) and before[i].end() <= b.start():
                i += 1
            if i and sentence.count(" ", before[i-1].end(), b.start()) <= GAP + 1:
                return True
    return False


def compile_queries(concepts, clauses, masks=()):
    keys = {t.key for t in concepts}
    if (len(keys) != len(concepts) or not 1 <= len(keys) <= 100
            or not 1 <= len(clauses) <= 200 or {r[0] for r in clauses} != keys):
        raise ValueError("Expected distinct concepts and a complete set of rules")
    exclusions = {key: _pattern(pattern) for key, pattern in masks}
    if not exclusions.keys() <= keys or len(exclusions) != len(masks):
        raise ValueError("Expected one exclusion group per known topic")
    grouped = defaultdict(list)
    for key, cue, left, right in clauses:
        if not cue.isascii() or not cue.isprintable() or not 1 <= len(cue.strip()) <= 128:
            raise ValueError("Invalid review cue")
        grouped[key].append((cue, _pattern(left), _pattern(right)))
    return tuple((t, _pattern(_clean(t.name)), grouped[t.key], exclusions.get(t.key)) for t in concepts)


def search_block(text, compiled):
    """Yield a topic at most once. Never infer the direction or force of an obligation."""
    sentences = tuple(filter(bool, (_clean(s) for s in _BREAK.split(text))))
    for topic, label, clauses, mask in compiled:
        direct = caution = False
        cues = set()
        for sentence in sentences:
            named = bool(label.search(sentence))
            filtered = mask.sub(lambda m: re.sub("[a-z0-9]+", "_", m.group()), sentence) if mask else sentence
            found = {cue for cue, a, b in clauses if _paired(filtered, a, b)}
            if named or found:
                direct |= named
                cues.update(found)
                caution |= bool(_CAVEAT.search(sentence))
        if direct or cues:
            yield topic.id, direct, tuple(sorted(cues)), caution


def scan(reader, originals, revision_id: UUID, original: OriginalContent, concepts: tuple[Concept, ...],
         clauses: tuple[tuple[str, str, str, str], ...], *, masks: tuple[tuple[str, str], ...] = ()) -> Scan:
    """Search a current English revision. No model, registration, or named target list."""
    compiled = compile_queries(concepts, clauses, masks)
    policy = fingerprint([VERSION, PROFILE, GAP, clauses, masks, [c.model_dump(mode="json") for c in concepts]])
    _active(reader, revision_id)
    source, order = read_order(reader, originals, revision_id, profile=PROFILE)
    if source.revision.language != "en" or source.revision.rights.collection != Permission.ALLOWED:
        raise SourceAccessDenied("English reading grant required")
    if source.revision.original != original or source.revision.id != revision_id or order.revision_id != revision_id:
        raise SourceIntegrityError("Unexpected source identity")
    anchors = {a.statement.id: a for a in source.anchors()}
    numbers = Counter(b.number for b in order.blocks if b.number)
    units = {}
    last = {}
    for index, block in enumerate(order.blocks):
        first = anchors[block.statements[0]]
        heading = _UNIT.match(first.fragment.text)
        if heading:
            name = f"{heading[1].title()} {heading[2]}"
            units[index] = (name, first)
            last[name] = index

    excluded = Counter()
    eligible = []
    found = []
    current = None
    for index, block in enumerate(order.blocks):
        if index in units:
            unit, marker = units[index]
            # Many editions reproduce the unit headings in a contents list.
            current = (unit, marker) if last[unit] == index else None
        number = block.number
        if not number:
            continue
        lines = tuple(anchors[s] for s in block.statements)
        first = lines[0]
        if numbers[number] != 1:
            excluded["ambiguous"] += 1
        elif block.kind != "paragraph" or block.issue or number != first.paragraph or not re.fullmatch(
                r"[0-9]+(?:[.][0-9]+){1,6}", number) or len(number) > 32:
            excluded["layout"] += 1
        elif not current:
            excluded["unit"] += 1
        elif page_screen(original, tuple(sorted({a.page for a in (*lines, current[1])}))) != "no_flag":
            excluded["page"] += 1
        else:
            eligible.append(block.id)
            text = " ".join(a.fragment.text for a in lines)
            for concept, label, cues, caution in search_block(text, compiled):
                choice = Selection(concept=concept, paragraph=number, page=first.page, unit=current[0])
                found.append((choice, block.id, current[1].statement.id, label, cues, caution))
    hits = []
    # Reuse the pointer locator to validate physical evidence. Nothing is registered.
    for i in range(0, len(found), 500):
        batch = found[i:i+500]
        pointers = locate(source, order, original, concepts, tuple(row[0] for row in batch))
        for entry, pointer in zip(batch, pointers, strict=True):
            if entry[1] != pointer.block or entry[0] != pointer.selection:
                raise SourceIntegrityError("Inconsistent paragraph proof")
            hits.append(Match(*entry, pointer.fingerprint))
    _active(reader, revision_id)
    return Scan(revision_id, policy, tuple(eligible), dict(excluded), tuple(hits))
