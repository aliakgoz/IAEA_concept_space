"""Separate, self-authored local model inputs. No publisher text or user queries."""

import hashlib
import json

from core.knowledge_model.bibliography import Citation
from core.knowledge_model.source import OriginalContent, Permission, SourceDocument, SourceRights
from evaluation.layout_reference import Line, make_document

VERSION = "control-room-search/1"  # Source edition is unchanged.
QUERY_VERSION = "english-search/2"
DOCUMENT = SourceDocument(key="example.test:records-training")
CITATION = Citation(
    code="LOCAL-HYBRID", title="Training file for the records team", series="Synthetic controls",
    publisher="Local test archive", year=2026, isbn="9780000000026",
    source_url="https://example.test/records-training.pdf",
)
RIGHTS = SourceRights(collection=Permission.ALLOWED, ai_processing=Permission.ALLOWED,
                      redistribution=Permission.ALLOWED,
                      basis="Self-authored training PDF and queries. Local model evaluation allowed.")
PAGES = (
    ("Release checks", (
        "An independent reviewer shall approve each change before release.",
        "The author shall not approve their own change.",
        "The manager may postpone release unless a deadline applies.",
        "Staff shall remove obsolete copies from the work area.",
        "The release log shall name the person who authorized the change.",
        "For the final inspection, see paragraph 2.3.",
    )),
    ("Inspection records", (
        "At Plant A, the inspector shall photograph damaged labels.",
        "At Plant B, the inspector may photograph damaged labels.",
        "A second inspector shall verify the seal before shipment.",
        "The team should record the cause of each defect.",
        "The records officer shall retain the inspection report for 10 days.",
        "The records officer shall retain the inspection photos for 110 days.",
    )),
    ("Training and review", (
        "New employees shall complete training before working alone.",
        "The coordinator should arrange a refresher course each year.",
        "The audit team shall check the effectiveness of corrective actions.",
        "The records officer shall store the backup in a separate building.",
        "The supervisor may reopen a case if new evidence appears.",
        "For course approval, see paragraph 1.1.",
    )),
)
PDF = make_document([
    [Line(f"h{i}", 44, 374, title, 19)] + [
        Line(f"p{i}-{j}", 44, 370 - 51*j, f"{i}.{j}. {text}")
        for j, text in enumerate(sentences, 1)
    ] for i, (title, sentences) in enumerate(PAGES, 1)
])
ORIGINAL = OriginalContent.from_bytes(PDF)

# Group, search phrase, supporting paragraph. None requires abstention.
# Each information need has at most one direct target. References are separate candidates.
QUERIES = (
    ("literal", "remove obsolete copies", "1.4"),
    ("literal", "verify the seal before shipment", "2.3"),
    ("literal", "effectiveness of corrective actions", "3.3"),
    ("literal", "shall not approve their own change", "1.2"),
    ("paraphrase", "Who signs off on modifications prior to publication?", "1.1"),
    ("paraphrase", "Which register identifies the approver?", "1.5"),
    ("paraphrase", "Where must the spare copy be kept?", "3.4"),
    ("paraphrase", "When can a closed case be opened again?", "3.5"),
    ("question", "What must new hires do before they can work unsupervised?", "3.1"),
    ("question", "Who should organize the yearly refresher course?", "3.2"),
    ("question", "Should the reason for each defect be documented?", "2.4"),
    ("question", "Who assesses whether corrective measures worked?", "3.3"),
    ("scope", "At Plant B, the inspector may photograph", "2.2"),
    ("exception", "postpone release unless a deadline applies", "1.3"),
    ("quantity", "inspection report for 10 days", "2.5"),
    ("quantity", "inspection photos for 110 days", "2.6"),
    ("negative", "The author shall approve their own change", None),
    ("negative", "At Plant B, the inspector shall photograph damaged labels", None),
    ("negative", "inspection report for 110 days", None),
    ("negative", "inspection photos for 10 days", None),
    ("negative", "postpone release even if a deadline applies", None),
    ("negative", "The team shall record the cause of each defect", None),
    ("negative", "Which supplier provides the fire extinguishers?", None),
    ("negative", "Who approves the annual budget?", None),
)
PROTOCOL = dict(limit=5, k=60, threshold=0.5, hops=1, ef=64, max_tokens=512)
DIGEST = hashlib.sha256(json.dumps(
    [QUERY_VERSION, VERSION, ORIGINAL.sha256, QUERIES, PROTOCOL], ensure_ascii=False, sort_keys=True,
    separators=(",", ":"),
).encode()).hexdigest()
