import ast
import json
import sys
import re
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

import pytest

from scripts.check_plan import inspect_plan

_ROOT = Path(__file__).resolve().parents[1]
_REQUIREMENT_ID = r"REQ-[A-Z]+-\d{3}"


def _read(path):
    return (_ROOT / path).read_text(encoding="utf-8")


def _table_rows(path):
    rows = []
    for line in _read(path).splitlines():
        if re.match(rf"^\| {_REQUIREMENT_ID} \|", line):
            rows.append([cell.strip() for cell in line.strip("|").split("|")])
    return rows


def test_requirements_matrix_and_stage_queue_agree():
    requirements = _table_rows("REQUIREMENTS.md")
    traceability = _table_rows("TRACEABILITY_MATRIX.md")
    queue = json.loads(_read("TASK_QUEUE.json"))["tasks"]

    registered = {row[0]: row for row in requirements}
    traced = {row[0]: row for row in traceability}
    ownership = {
        identifier: task["id"] for task in queue for identifier in task["requirement_ids"]
    }
    assert len(registered) == len(requirements)
    assert len(traced) == len(traceability)
    assert len(ownership) == sum(len(task["requirement_ids"]) for task in queue)
    assert registered.keys() == traced.keys() == ownership.keys()

    task_dependencies = {task["id"]: task["dependencies"] for task in queue}
    assert len(task_dependencies) == len(queue)
    assert all(dependency in task_dependencies for deps in task_dependencies.values() for dependency in deps)
    assert set(TopologicalSorter(task_dependencies).static_order()) == set(task_dependencies)
    for identifier, task_id in ownership.items():
        requirement = registered[identifier]
        trace = traced[identifier]
        assert trace[2] == task_id
        assert requirement[2] == str(int(task_id.removeprefix("TASK-")))
        assert re.split(r"[.;]", trace[-1], maxsplit=1)[0] == requirement[-1]


def test_source_documents_are_covered_by_the_baseline_audit():
    audit = _read("documentation/BASELINE_AUDIT.md")
    architecture, master_prompt = audit.split("## Master prompt coverage", 1)
    master_prompt, _ = master_prompt.split("## NROKS scope", 1)
    registered = {row[0] for row in _table_rows("REQUIREMENTS.md")}
    for path, section in [("ARCHITECTURE.md", architecture), ("MASTER_PROMPT.md", master_prompt)]:
        baseline = _read(path)
        expected = set(re.findall(r"^## (\d+)\.", baseline, re.MULTILINE))
        expected.update(re.findall(r"^## (Appendix [A-Z])\b", baseline, re.MULTILINE))
        mapping = re.findall(r"^\| (\d+|Appendix [A-Z]) \| .*? \| (.*?) \|$", section, re.MULTILINE)
        assert len(mapping) == len(expected)
        assert {heading for heading, _ in mapping} == expected
        for _, row in mapping:
            identifiers = set(re.findall(_REQUIREMENT_ID, row))
            assert identifiers
            assert identifiers <= registered


def test_core_has_no_provider_ui_or_storage_imports():
    allowed = sys.stdlib_module_names | {"core", "pydantic"}
    for path in (_ROOT / "core").rglob("*.py"):
        for statement in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(statement, ast.Import):
                modules = [item.name for item in statement.names]
            elif isinstance(statement, ast.ImportFrom) and statement.module and not statement.level:
                modules = [statement.module]
            else:
                continue
            assert {module.split(".")[0] for module in modules} <= allowed, str(path)


def test_ready_queue_preserves_stage_gates_and_visible_blockers():
    plan = json.loads(_read("TASK_QUEUE.json"))
    stage = {item["id"]: item for item in plan["tasks"]}
    result = inspect_plan(plan)
    assert result["ready"][:3] == ["TASK-002-N", "TASK-003-D3", "TASK-002-J"]
    steps = {item["id"]: item for s in stage.values() for item in s.get("subtasks", [])}
    assert set(steps["TASK-003-C"]["dependencies"]) == {"TASK-002-F", "TASK-003-B"}
    assert steps["TASK-003-C"]["status"] == "completed" and steps["TASK-003-C"]["evidence"]
    assert steps["TASK-003-E"]["dependencies"] == ["TASK-003-C"]
    first, second, third = steps["TASK-003-D"]["subtasks"]
    assert first["id"] == "TASK-003-D1" and first["status"] == "completed" and first["evidence"]
    assert second["dependencies"] == [first["id"]] and third["dependencies"] == [second["id"]]
    assert second["status"] == "completed" and second["evidence"]
    assert third["id"] == "TASK-003-D3" and third["status"] == "in_progress"
    assert third["evidence"] and third["id"] in result["ready"]
    assert second["id"] not in result["ready"]
    assert steps["TASK-003-D"]["status"] == "in_progress"
    worker = steps["TASK-003-E"]
    assert worker["status"] == "in_progress"
    first, second, third = worker["subtasks"]
    assert first["status"] == "completed" and first["evidence"]
    assert second["dependencies"] == [first["id"]] and third["dependencies"] == [second["id"]]
    assert second["status"] == "completed" and second["evidence"]
    assert second["id"] not in result["ready"]
    assert third["id"] in result["blocked"]
    assert "TASK-002-J" in result["ready"]
    for key in steps["TASK-003-C"]["dependencies"]:
        assert steps[key]["status"] == "completed" and steps[key]["evidence"]
    work = {item["id"]: item for item in stage["TASK-002"]["subtasks"]}
    assert work["TASK-002-D"]["status"] == "completed" and work["TASK-002-D"]["evidence"]
    assert work["TASK-002-G"]["status"] == "completed" and work["TASK-002-G"]["evidence"]
    assert work["TASK-002-H"]["dependencies"] == ["TASK-002-D"]
    assert work["TASK-002-H"]["status"] == "completed" and work["TASK-002-H"]["evidence"]
    assert work["TASK-002-K"]["dependencies"] == ["TASK-002-H"]
    assert work["TASK-002-K"]["status"] == "completed" and work["TASK-002-K"]["evidence"]
    assert work["TASK-002-L"]["dependencies"] == ["TASK-002-K"]
    for task in ("TASK-002-L", "TASK-002-E"):
        assert work[task]["status"] == "completed" and work[task]["evidence"]
        assert task not in result["blocked"] and task not in result["ready"]
    assert work["TASK-002-M"]["dependencies"] == ["TASK-002-L", "TASK-002-E"]
    assert work["TASK-002-M"]["status"] == "completed" and work["TASK-002-M"]["evidence"]
    assert work["TASK-002-N"]["dependencies"] == ["TASK-002-M"]
    assert stage["TASK-003"]["completion_dependencies"] == ["TASK-002"]
    assert stage["TASK-003"]["subtasks"][0]["dependencies"] == ["TASK-002-C"]
    assert len(_table_rows("REQUIREMENTS.md")) >= 96


def test_nested_dependencies_reject_bad_edits():
    def tasks():
        plan = json.loads(_read("TASK_QUEUE.json"))
        return plan, {item["id"]: item for item in plan["tasks"]}

    plan, stage = tasks()
    stage["TASK-004"]["status"] = "ready"
    with pytest.raises(ValueError, match="Premature start"):
        inspect_plan(plan)
    plan, stage = tasks()
    stage["TASK-003"]["dependencies"] = ["TASK-002"]
    with pytest.raises(CycleError):
        inspect_plan(plan)
    plan, stage = tasks()
    stage["TASK-003"]["subtasks"][0]["dependencies"] = ["TASK-UNKNOWN"]
    with pytest.raises(ValueError, match="Unknown task references"):
        inspect_plan(plan)
    plan, stage = tasks()
    stage["TASK-003"]["status"] = "completed"
    with pytest.raises(ValueError, match="Unfinished dependencies|Inactive parent"):
        inspect_plan(plan)
