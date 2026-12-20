"""Exercise local checkpoints with deterministic fixtures, separate from model quality."""

import json
from datetime import UTC, datetime
from types import SimpleNamespace

import numpy as np
import pytest

from core.knowledge_model.execution import ExecutionOutcome, ModelExecution
from evaluation.concept_alignment import Reference, compare, evaluate
from infrastructure.bge import digest
from scripts.measure_concept_alignment import BATCH, KEYS, score, validate


class Fixture:
    version = "test-only"

    def __init__(self, stop=False):
        self.executions = []
        self.stop = stop

    def record(self, inputs):
        now = datetime.now(UTC)
        self.executions.append(ModelExecution(
            key="test-" + str(len(self.executions)), provider="local/cpu", model_name="fixture",
            model_version="1", configuration_version=self.version, started_at=now,
            recorded_at=now, finished_at=now, outcome=ExecutionOutcome.SUCCEEDED,
            input_refs=(digest(inputs),), output_refs=(digest([self.version, inputs]),)))

    def encode(self, texts):
        self.record(texts)
        return [SimpleNamespace(dense=np.array([1.0])) for _ in texts]

    def score(self, pairs):
        if self.stop and len(self.executions) == 3:
            raise InterruptedError()
        self.record(pairs)
        return [float(i % len(KEYS)) / len(KEYS) for i in range(len(pairs))]


def test_resume_takes_no_model_input_from_targets(tmp_path):
    questions = [f"Who is responsible for work item {i}?" for i in range(BATCH+1)]
    with pytest.raises(InterruptedError):
        score(Fixture(True), questions, tmp_path)
    assert sorted(v.name for v in tmp_path.iterdir()) == ["dense.json", "pairs-000.json"]
    model = Fixture()
    current = score(model, questions[::-1], tmp_path)
    assert len(model.executions) == 1
    idle = Fixture()
    assert score(idle, questions, tmp_path) == current and not idle.executions
    assert all("responsible" not in v.read_text() for v in tmp_path.iterdir())
    with pytest.raises(ValueError, match="mismatch"):
        score(idle, questions[:-1], tmp_path)
    idle.version = "changed"
    with pytest.raises(ValueError, match="mismatch"):
        score(idle, questions, tmp_path)
    file = tmp_path / "pairs-000.json"
    contents = json.loads(file.read_text())
    contents["matrix"][0][0] += .125
    file.write_text(json.dumps(contents))
    with pytest.raises(ValueError, match="digest"):
        score(Fixture(), questions, tmp_path)


def test_distinct_questions_may_share_a_block(tmp_path):
    prompts = ["Why does the owner retain the duty?", "How do we assess the vendor?", "Who is accountable?"]
    result = score(Fixture(), prompts, tmp_path)
    refs = [Reference(prompts[0], KEYS[-1], "a"), Reference(prompts[1], KEYS[-2], "a"),
            Reference(prompts[2], KEYS[-1], "b")]
    output = evaluate(result, refs[::-1])
    assert output == evaluate(result, refs)
    assert output["blocks"] == 2 and output["stats"]["full"] == dict(top1=2, top3=3, top5=3)
    assert output["reverse"][KEYS[-1]]["full"]["first"] == ["a", "b"]
    assert output["reverse"][KEYS[-1]]["full"]["found"] == 2
    with pytest.raises(ValueError, match="block"):
        evaluate(result, [*refs[:2], Reference(prompts[2], KEYS[-1], "a")])
    with pytest.raises(ValueError, match="reference"):
        evaluate(result, refs[:-1])
    result["scores"][0][0] = float("nan")
    with pytest.raises(ValueError, match="matrix"):
        evaluate(result, refs)


def test_unknowns_and_rejected_inputs():
    assert compare({1, 2, 3, 4, 5}, {1, 2}, {1, 3, 5}, {1, 2, 3, 4}) == dict(
        reference=4, label=2, paired=2, both=1, added=1, found=3, missed=1, unjudged=1)
    for candidate, target in [({1}, {1, 3}), ({2, 3}, {1}), ({1}, set())]:
        with pytest.raises(ValueError):
            compare({1, 2}, candidate, {2}, target)
    for values in ([], ["two\nlines?"], ["Same?", "Same?"], ["a"*256+"?"],
                   [{"text": "Who?", "target": "test"}], ["No question"], [1]):
        with pytest.raises(ValueError):
            validate(values)
